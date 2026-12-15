# face-stripes

Evens out coloured light stripes (prism bands, coloured shadows) on faces in a photo, and saves the fix as a revertible edit in Apple Photos.

## Use

On a file (needs [uv](https://docs.astral.sh/uv/), which installs the
dependencies on first run):

    ./face_stripes.py IN.heic OUT.heic [--debug DIR] [--set key=value ...]

On a photo in Apple Photos, saved as an edit you can revert (macOS 14+). Build
once, from this folder:

    swiftc -O photos_edit.swift -o ~/bin/photos-edit \
      -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist \
      -Xlinker photos_edit-Info.plist

then:

    photos-edit IMG_9539 --preview ~/Desktop/test.heic   # try it, library untouched
    photos-edit IMG_9539                                 # save the fix as an edit
    photos-edit IMG_9539 --revert                        # back to the original

`photos-edit` runs the `face_stripes.py` next to its source, so keep the two
together.

## Notes

- `face_stripes.py`: MediaPipe's multiclass selfie segmenter finds skin, then
  each person's light colour is pulled back toward a reference skin tone. The
  docstring at the top describes the method and the `--set` keys.
- Keeps the input's colour profile, EXIF and resolution. JPEG output is written
  at quality 95, HEIC at 90.
- The segmenter model is downloaded once to `~/.cache/face_stripes/`.

## Origin

Started on the `claude/face-stripes` branch of
[vinayaugustine/blog](https://github.com/vinayaugustine/blog) and moved here.
