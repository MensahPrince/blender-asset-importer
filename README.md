# Asset Importer

Blender 5.1+ extension for importing assets from a folder library, starting with brushes.

- `scripts/check.sh`: validate, build `dist/asset_importer.zip`, and smoke-test in an isolated profile.
- Install: Preferences > Get Extensions > Install from Disk, and choose the zip.
- Use: 3D Viewport sidebar (N) > Assets tab.

Each asset type is a module in `asset_importer/importers/`, implementing `discover()` and `import_assets()`.

Two types can be imported:

- **Brushes from Blend Files**: existing brushes, with matching icons and texture folders.
- **Brushes from Images**: makes a sculpt brush from each TIFF, PSD, PSB, PNG, EXR, TGA, BMP,
  WebP or JPEG. Layered PSDs need Photoshop's Maximize Compatibility. Color and normal maps,
  icons, and images that belong to a brush file are skipped.

The first import into a new asset folder must start in Object Mode: Blender 5.1 can crash
when a library is added while an asset shelf is loading.

Brushes are packed with their textures into one file per category, at
`<asset folder>/<pack> - <category>.brushes.blend`. The asset folder is set in
Preferences > Add-ons > Asset Importer, and defaults to Blender's User Library. Files are
verified before being moved there. The source is never modified and not needed afterwards.

To test image brushes by sculpting: `scripts/check_images.sh`.
To test against a real pack: `PACK=/path/to/pack scripts/check.sh`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
