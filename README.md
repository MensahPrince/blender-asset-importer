# Asset Importer

Blender 5.1+ extension for importing assets from a folder library, starting with brushes.

- `scripts/check.sh`: validate, build `dist/asset_importer.zip`, and smoke-test in an isolated profile.
- Install: Preferences > Get Extensions > Install from Disk, and choose the zip.
- Use: 3D Viewport sidebar (N) > Assets tab.

Each asset type is a module in `asset_importer/importers/`, implementing `discover()` and `import_assets()`.

Brushes are packed with their textures into one file per category, at
`<asset folder>/Asset Importer/<pack>/<category>.blend`. The asset folder is set in
Preferences > Add-ons > Asset Importer, and defaults to Blender's User Library. Files are
verified before being moved there. The source is never modified and not needed afterwards.

To test against a real pack: `PACK=/path/to/pack scripts/check.sh`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
