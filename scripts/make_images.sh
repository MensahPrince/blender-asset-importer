#!/usr/bin/env bash
# Generate sample images for check_images.sh. Needs ImageMagick.
set -euo pipefail
out="$1"
rm -rf "$out"
mkdir -p "$out/Icons"
cd "$out"
base() { magick -size 256x256 radial-gradient:white-black -colorspace Gray "$@"; }
base -depth 16 -define png:bit-depth=16 f_png16_height.png
base -depth 8 -define png:bit-depth=8 f_png8.png
base -depth 8 f_tif8.tif
base -depth 16 f_tif16.tif
base -depth 32 -define quantum:format=floating-point f_tiffloat.tif
base -quality 98 f_jpg.jpg
base f_bmp.bmp
base f_tga.tga
base -quality 98 f_webp.webp
base -depth 8 f_psd8.psd
base -depth 16 -type TrueColor f_psd16.psd
base -depth 8 -type TrueColor f_psb.psb
base -depth 8 -colorspace CMYK f_cmyk.psd
base f_layers_tmp.png
magick f_layers_tmp.png f_layers_tmp.png \( f_layers_tmp.png -negate \) -colorspace sRGB -type TrueColor f_layers.psd
rm f_layers_tmp.png
magick -size 256x256 xc:none -fill white -draw 'circle 128,128 128,10' shape_white.png
magick -size 256x256 xc:none -fill black -draw 'circle 128,128 128,10' shape_black.png
magick shape_white.png shape_psd.psd
magick -size 512x128 gradient:white-gray20 -colorspace Gray wide.png
magick -size 256x256 gradient:white-black -colorspace Gray -depth 16 mid_ramp.tif
magick -size 64x64 gradient:white-black dup.jpg
magick -size 64x64 gradient:white-black dup_height.tif
cp dup.jpg brick_normal.jpg
cp dup.jpg rock_color.jpg
cp dup.jpg Icons/thumb.jpg
magick -size 64x64 xc:black blank.png
magick -size 64x64 xc:none blank_clear.png
head -c 2000 f_psd16.psd > broken.psd
echo junk > junk.jpg
