# Unity Inventory and Cross-Domain Evidence

## Unity inventory: schema and provenance

**src/asset_inventory.py** owns a separate SQLite database at `.kyouka_asset_inventory.sqlite3` under the selected output directory. It is distinct from `master.db` and the small JSON content-profile cache.

Current schema version: 5. Current Unity text scanner version: 1.

Ordinary Unity bundle extraction and inspection are bounded by an application-level ceiling of 100,000 serialized objects per bundle. The metadata-inspection path is additionally limited to 100,000 extracted Japanese text fields, 64 MiB cumulative raw TextAsset payload bytes before JSON decoding, and 64 MiB cumulative extracted Japanese UTF-8 text. Inspection concurrency is capped at two workers. When any limit is exceeded, the bundle scan fails as a whole; no partial content summary/object inventory is committed, and the raw bundle is retained. For content-profile indexing, each worker's object records are written to the SQLite inventory as soon as the result arrives, then released; only the small content summary is retained across bundles. These are application collection limits, not an RSS limit on UnityPy's internal load/decompression/TypeTree allocations.

Legacy v1/v3 → v4 object/text migration reads `unity_objects` and `unity_object_texts` through separate `fetchmany()` cursors with a maximum batch size of 512 rows. It preserves `ORDER BY bundle_id, object_id` for stable per-bundle `object_index` assignment and `ORDER BY text_id` for text identity. Both copies and the final table swap remain inside one `BEGIN IMMEDIATE` transaction; any copy error rolls back temporary object/text tables. The v5 provenance migration then renames the old `bundles.content_hash` column to `pool_token` (the value stored there was `AssetBundle.hash`, the CDN pool URL token), and adds digest/local-file integrity columns without dropping existing bundle/object/text rows. A failed later object migration can be retried: the v5 bundle migration is idempotent while `PRAGMA user_version` remains old until the full initialization succeeds.

Logical tables:
- **bundles** — TruthVersion, manifest name, original CDN-relative path and filename, `pool_token` (CDN URL token; not a content digest), `manifest_content_md5` (manifest field-2 byte digest, when present), `expected_size`, actual local byte count, `local_md5`, `local_sha256`, local path, index timestamp, text-scan version. Search APIs keep `content_hash` as a compatibility alias for `pool_token`; new code must use the explicit `pool_token` name.
- **unity_objects** — bundle foreign key, per-bundle `object_index` identity, Unity Path ID metadata, object type/name, container path, name-read error, MonoScript class/namespace/assembly.
- **unity_object_texts** — object foreign key, serialized field path, exact Japanese source string.

Important operations:
- `index_bundle` — transactional indexing/re-indexing of one bundle identity and its objects/text fields. If the raw file exists, it streams the file once to calculate actual size, MD5, and SHA-256; it verifies expected size and manifest MD5 before replacing existing object/text rows. A missing raw file is rejected when a manifest MD5 is supplied.
- `contains_bundle` / `has_current_text_scan` — compare TruthVersion, manifest, raw path, pool token, expected size, and (when supplied by the current manifest) manifest content MD5. Older indexes without the digest are treated as stale and re-indexed when a safe local file is available.
- `search_objects` — searches object name, container, script name, bundle name/path, and Japanese text.
- `list_bundle_objects` — lists object rows for one exact manifest/path/version.
- `search_japanese_text` / `iter_japanese_text_entries` — text search and translation-ready streaming export.
- `find_exact_japanese_texts` — exact string equality, batched text parameters, optional active TruthVersion restriction.
- `find_object_identifier_matches` — typed DB ID token searches in `object_name`/`container` only.
- `stats` — bundle/object/Japanese-field counts.

The inventory preserves original manifest-relative path and CDN pool token separately from the manifest MD5 and locally calculated hashes. Same basename at different paths is not one bundle. Schema v4 uses `object_index` as the per-bundle object identity because Path IDs are scoped to SerializedFiles; Path ID remains searchable metadata. Schema v5 adds `manifest_content_md5`, `actual_size`, `local_md5`, and `local_sha256`; it migrates the legacy `content_hash` value to `pool_token` because that legacy value was the CDN URL token. The actual local hashes describe the exact file inspected at index time and are provenance snapshots, not permanent guarantees that the file has not changed since. Re-indexing uses the transactional `index_bundle()` operation to replace object/text rows and update `text_scan_version`. Current manifest MD5 changes make an old index stale; the indexer verifies the local file against the active manifest before replacing stored rows.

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

The manifest-name allowlist is an additional exact scope, not a semantic-ownership claim. Queries without a manifest-name allowlist preserve their previous manifest search behavior.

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

A name such as `storydata_1209003` can match DB query role `skill_id=1209003`. The report must preserve `skill_id` as the originating role, not relabel it as `story_id`. Numeric namespaces may collide.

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
