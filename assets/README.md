# Kyouka Asset Explorer — Visual Assets

This directory contains the desktop application's visual resources and helper modules. Keep artwork separate from Python code so it can be replaced without editing the application.

## Supported files

| File | Purpose | Recommended format |
| :--- | :--- | :--- |
| Splash_N.jpg | Startup splash artwork (for example, Splash_1.jpg) | JPEG, 600 × 400 px |
| Service.gif | Optional animated image in the Support the Creator dialog | GIF, approximately 600 × 338 px |
| kyouka.ico | Optional custom Windows application icon | Multi-resolution ICO |

## Adding splash images

1. Add the image to this directory.
2. Name it Splash_1.jpg, Splash_2.jpg, Splash_3.jpg, and so on.
3. Keep the aspect ratio close to 3:2 and optimize the JPEG file size.
4. No code changes are required; matching images are discovered automatically.

## Support artwork

The support dialog uses Service.gif when it is present. The animation is decoded lazily, one frame at a time, and a single display image is reused. If the file is missing or unreadable, the dialog displays a clean text fallback.

## Application icon

Place a square, multi-resolution icon at kyouka.ico. Include common sizes such as 16, 24, 32, 48, 64, 128, and 256 px. The generated Kyouka palette icon is used when a custom icon is not supplied.

## Artwork ownership and licensing

Only add artwork you created or are authorized to redistribute. Preserve the creator's attribution and any license notice. Do not copy artwork from another project merely because it is available in a public repository. Keep filenames and the asset discovery rules intact.
