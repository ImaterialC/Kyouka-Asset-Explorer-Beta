# Unity Inventory and Cross-Domain Evidence

## Unity inventory: schema and provenance

**src/asset_inventory.py** owns a separate SQLite database at `.kyouka_asset_inventory.sqlite3` under the selected output directory. It is distinct from `master.db` and the small JSON content-profile cache.

Current schema version: 6. Current Unity text scanner version: 2. Schema v6 adds per-object parser identity, parse status, and bounded parse-error metadata; scanner v2 forces previously indexed bundles to be inspected again so binary Story TextAssets are indexed.

Ordinary Unity bundle extraction and inspection are bounded by an application-level ceiling of 100,000 serialized objects per bundle. The metadata-inspection path is additionally limited to 100,000 extracted Japanese text fields, 64 MiB cumulative raw TextAsset payload bytes before JSON decoding, and 64 MiB cumulative extracted Japanese UTF-8 text. Inspection concurrency is capped at two workers. When any limit is exceeded, the bundle scan fails as a whole; no partial content summary/object inventory is committed, and the raw bundle is retained. For content-profile indexing, each worker's object records are written to the SQLite inventory as soon as the result arrives, then released; only the small content summary is retained across bundles. These are application collection limits, not an RSS limit on UnityPy's internal load/decompression/TypeTree allocations.

Legacy v1/v3 → v4 object/text migration reads `unity_objects` and `unity_object_texts` through separate `fetchmany()` cursors with a maximum batch size of 512 rows. It preserves `ORDER BY bundle_id, object_id` for stable per-bundle `object_index` assignment and `ORDER BY text_id` for text identity. Both copies and the final table swap remain inside one `BEGIN IMMEDIATE` transaction; any copy error rolls back temporary object/text tables. The v5 provenance migration renames the old `bundles.content_hash` column to `pool_token` (the value stored there was `AssetBundle.hash`, the CDN pool URL token), and adds digest/local-file integrity columns. The v6 migration adds `content_parser`, `content_parse_status`, and `content_parse_error` to `unity_objects`, preserving all existing object/text rows. For pre-v4 inventories, the added parser columns are copied through the transactional object-table rebuild. `PRAGMA user_version` advances only after the complete initialization succeeds.

Logical tables:
- **bundles** — TruthVersion, manifest name, original CDN-relative path and filename, `pool_token` (CDN URL token; not a content digest), `manifest_content_md5` (manifest field-2 byte digest, when present), `expected_size`, actual local byte count, `local_md5`, `local_sha256`, local path, index timestamp, text-scan version. Search APIs keep `content_hash` as a compatibility alias for `pool_token`; new code must use the explicit `pool_token` name.
- **unity_objects** — bundle foreign key, per-bundle `object_index` identity, Unity Path ID metadata, object type/name, container path, name-read error, MonoScript class/namespace/assembly, and optional payload parser/status/error provenance.
- **unity_object_texts** — object foreign key, serialized field path, exact Japanese source string.

Important operations:
- `index_bundle` — transactional indexing/re-indexing of one bundle identity and its objects/text fields. If the raw file exists, it streams the file to calculate actual size, MD5, and SHA-256; it verifies expected size and manifest MD5 before replacing existing object/text rows. Production scan callers also pass the SHA-256 captured before inspection, which is checked again immediately before the transaction so worker results cannot be committed under a digest for different bytes. A missing raw file is rejected when a manifest MD5 is supplied.
- `contains_bundle` / `has_current_text_scan` — compare TruthVersion, manifest, raw path, pool token, expected size, optional manifest content MD5, and the current local SHA-256 when supplied. All production inventory-reuse decisions supply the freshly measured local digest; a missing or changed stored digest invalidates the scan, so legacy rows without local SHA-256 are re-indexed when safe local bytes are available.
- `search_objects` — searches object name, container, script name, bundle name/path, and Japanese text.
- `list_bundle_objects` — lists object rows for one exact manifest/path/version.
- `search_japanese_text` / `iter_japanese_text_entries` — text search and translation-ready streaming export.
- `find_exact_japanese_texts` — exact string equality, batched text parameters, optional active TruthVersion restriction.
- `find_object_identifier_matches` — typed DB ID token searches in `object_name`/`container`, enforcing each query's optional exact `manifest_names` allowlist against local inventory too. Story-ID TextAsset hits additionally include their indexed Japanese source fields and parser outcome.
- `stats` — bundle/object/Japanese-field counts.

The inventory preserves original manifest-relative path and CDN pool token separately from the manifest MD5 and locally calculated hashes. Same basename at different paths is not one bundle. Schema v4 uses `object_index` as the per-bundle object identity because Path IDs are scoped to SerializedFiles; Path ID remains searchable metadata. Schema v5 adds `manifest_content_md5`, `actual_size`, `local_md5`, and `local_sha256`; schema v6 adds parser identity/status/error fields to `unity_objects`. The legacy `content_hash` value is migrated to `pool_token` because it was the CDN URL token. Scanner version 2 makes older scans stale so selected bundles are re-inspected for Story payload text. The actual local hashes describe the exact file inspected at index time and are provenance snapshots, not permanent guarantees that the file has not changed since. Production inspection paths bind the worker result to the captured SHA-256 with a post-scan check and a final `index_bundle(expected_local_sha256=...)` check, including the metadata-only indexing path. Re-indexing uses transactional `index_bundle()` to replace object/text rows and update `text_scan_version`. Current manifest MD5 changes make an old index stale; the indexer verifies the local file against the active manifest before replacing stored rows.

Do not write raw Unity payloads into this inventory. It is a metadata/text index, not an asset archive.

---

## DB ↔ CDN ↔ Unity evidence model

Modules:
- **src/metadata_asset_links.py** creates typed DB-derived CDN query plans.
- **src/metadata_unity_links.py** collects DB source strings and combines observations from Master DB, CDN candidates, and local Unity inventory.
- **src/dataminer.py** coordinates the operation.
- **src/gui.py** exposes Cross-check DB ↔ Unity Text and selected-bundle inspection.

### Typed CDN queries

`MetadataAssetQuery` includes:
- value;
- role (for example `unit_id`, `story_id`, `skill_id`, `action_id`, `prefab_id`, `homescreen_voice_filename`, `guildhouse_voice_filename`);
- allowed manifest kinds;
- optional exact manifest-name allowlist (`manifest_names`, case-insensitive);
- explanatory evidence string.

For the documented skill icon relation, `skill_data.icon_type` produces the `icon_skill_<icon_type>` filename query scoped to `icon2_assetmanifest`. This resolves a supporting icon resource only; skill names/descriptions remain Master DB data and must not be reported as Unity bundle text.

For Story metadata, story_id candidates are scoped to storydata2_assetmanifest, the documented manifest for the storydata_<story_id>.unity3d family. This limits filename discovery to the relevant Story family; it does not prove that the matching bundle contains the selected Story text. The acquired bundle must still be inspected for internal TextAsset/container/object evidence. Character-story requirement_id and its linked Unit/prefab/background/still queries remain separate typed candidates and are not forced into the Story manifest.

The manifest-name allowlist is an additional exact scope, not a semantic-ownership claim. The local Unity identifier search applies the same allowlist to indexed bundle manifests; queries without a manifest-name allowlist preserve their previous cross-manifest behavior.

A numeric collision is possible: `1209003` may exist in both `story_id` and `skill_id` namespaces. Preserve the originating role. Never reinterpret an ID's role from a matching bundle filename.

### Japanese exact-string evidence

The selected Master DB result is scanned for Japanese scalar text fields. Each reference preserves:
- source table;
- record key;
- field path within values;
- exact Japanese source string;
- display title.

For skill records, nested Unit/skill/action/override rows retain original source-table labels and their own keys. Derived annotations are excluded from source extraction.

The local inventory is queried by exact string equality, not substring or LIKE. The search is scoped to active TruthVersion. Shared strings can match more than one bundle; that does not establish ownership.

### Internal Unity identifier-token evidence

`find_object_identifier_matches` scans `object_name` and `container`. It excludes bundle filenames and Japanese text because those are separate evidence channels.

The search:
- uses typed query roles whose manifest kinds include `asset_bundle`;
- performs a bounded SQLite pass for the identifier batch;
- checks complete token boundaries in Python;
- allows underscore and punctuation as separators;
- does not match a numeric suffix embedded in a longer alphanumeric token (`1209003` must not match `12090030`);
- retains role, value, matched field/value, Path ID, type, object/container, script metadata, and bundle identity.

A name such as `storydata_1209003` can match DB query role `skill_id=1209003` when that query is unscoped; preserve the originating role, not the filename's apparent namespace. Story-ID queries are scoped to `storydata2_assetmanifest` in both CDN candidate discovery and local inventory search. Numeric namespaces may collide.

### Binary Story TextAsset inspection

When a TextAsset is classified as Story data (by its internal object name or the selected Story bundle name), `src/asset_bundle.py` uses the existing `deserialize_story_raw()` parser and extracts Japanese-bearing command arguments into the ordinary text inventory. It deliberately stores raw command argument values rather than display-normalized `deserialize_story()` output, so placeholders and escape sequences remain available for exact source comparison. UnityPy exposes `TextAsset.m_Script` as a `str` decoded with UTF-8/`surrogateescape`; Kyouka re-encodes it with the same handler before parsing, restoring the exact original bytes. The same byte-preserving round trip is used when applying the cumulative raw-TextAsset byte budget. Bytes and memoryviews are passed through unchanged.

Each Story TextAsset records:
- `content_parser = story_deserializer_raw_v1`;
- `content_parse_status`: `parsed`, `no_commands`, or `failed`;
- a bounded `content_parse_error` where applicable;
- extracted field paths such as `story.commands[0].arguments[1]` and exact Japanese source strings.

Only Story-ID object-identifier matches expose these indexed Story TextAsset fields in the DB↔Unity result. The raw Story bundle bytes are never stored in the inventory or modified by inspection. A failed/no-command parse remains an explicit outcome; it does not erase the object row or raw download. Synthetic tests cover valid/truncated payloads and UnityPy's surrogateescaped-string return path. Independent read-only inspection of three user-supplied real samples found matching Story TextAsset command streams and Master DB title/subtitle fields; two also match exact Story-manifest size and field-2 MD5. This is sample-level evidence, not proof for untested IDs or TruthVersions. The application integration fix is tracked in candidate 1.0.70.

### Evidence levels

| Evidence level | Meaning | What it does not prove |
| :--- | :--- | :--- |
| identifier_candidate | DB-derived typed ID/filename convention matched a CDN manifest target. | That the file contains requested content. |
| exact_text_match | A full Japanese source string exists as an exact serialized Unity string. | That the object owns/implements the DB record; shared strings can exist. |
| unity_object_identifier | A complete typed ID token exists in a Unity object name or container. | The semantic meaning of the object or correctness of the ID namespace. |
| identifier_and_object_match | A CDN candidate and typed object-token hit share the same manifest/raw CDN path and equal non-empty CDN pool token. | Semantic ownership; this remains token-level evidence. |
| combined | A CDN candidate and exact Japanese text match share the same manifest/raw CDN path and equal non-empty CDN pool token. Where both observations include manifest content MD5, those digests must agree. | Semantic ownership or proof that a script implements the DB row. |

`combined` and `identifier_and_object_match` require both sources to expose the same non-empty CDN pool token and same manifest/path identity. If both sources also carry manifest content MD5, those values must agree; contradictory digests keep the observations separate. Do not call the CDN pool token a content MD5. The indexed local MD5/SHA-256 are recorded separately and identify the bytes inspected at that time.

`MetadataAssetMatch.path` and `MetadataAssetMatch.raw_path` are deliberately different namespaces. `path` is relative to the selected output directory and is used by `download_cdn_assets()` to resolve the exact current manifest entry; `raw_path` is the original CDN/manifest-relative path stored by the Unity inventory and used for cross-evidence matching. Compare candidate `raw_path` with inventory `raw_path`, not candidate local `path`. The explicit download resolver continues to validate the local path, filename, size, CDN pool token, and manifest content MD5 against the current manifest before queueing bytes.

### Selected AssetBundle inspection

The report enables **Download & Inspect Selected Bundle** only for an uninspected `identifier_candidate` whose kind is `asset_bundle` and when UnityPy is available. It:
1. asks explicit confirmation with filename, manifest, path, TruthVersion, and expected size;
2. converts the selected row into one exact target;
3. passes that target to the existing downloader, which revalidates the current manifest entry/file metadata;
4. inspects/indexes only the selected bundle;
5. reruns cross-reference for the same Master DB record.

Sound/movie candidates and rows already having exact text evidence are not eligible for this Unity object inspection action. It must not download the full candidate list.
