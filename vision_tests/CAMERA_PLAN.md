# Camera / lost-item plan (to do later)

Context: tests on the 0.3 MP office photos (see `RESULTS.md`). Pretrained models can't name items that are
only 10–60 px wide. Change detection against an empty-room photo finds them, and runs cheaply on the board.

## Pipeline
1. **Trigger:** the camera only runs when CSI says the room turned EMPTY (privacy: normally no people in frame).
2. **Board: change detection** at 160×120 against the stored empty-room reference
   (grayscale → blur → align small shift → brightness match → difference → threshold → blobs).
   This is already prototyped in `change_detect.py`; port it to C on the ESP32-S3.
3. **Board: crop** each changed spot out of the **full 640×480** photo (more detail than the 160×120 map).
4. **Board: privacy filter before sending**
   - drop crops that look like a person (very large or tall blobs)
   - optional: on-board face detector (Espressif ESP-DL pretrained face detection) and blur faces
5. **Board → server: send only the crops** (~2–5 kB each JPEG), plus room, desk position and time.
6. **Server: classify the crop**
   - open-vocabulary model (CLIP / YOLO-World) choosing from **our list**: umbrella, coffee cup, bottle,
     phone, laptop, backpack, keys, jacket, book, headphones …
   - or a vision AI model (e.g. Claude API) for a free-text description ("purple folded umbrella"); needs internet, small cost per image
7. **Website: lost & found entry** "Desk 3 – possible umbrella (78%) – found 14:32" + blurred crop.

## To do
- [ ] Fix the frozen camera init in Velxio: copy the settings from Velxio's own XIAO Sense camera example
      ("Camera photos to microSD"); current pin map is the Seeed standard one.
- [ ] New test photos with a **fixed camera position** (phone on a stand), aimed more at the desks:
      1 empty reference + several with items (umbrella, cup, phone, bottle, keys) at different desks.
- [ ] Port change detection to C on the board, measure time in Velxio.
- [ ] Server classifier: compare CLIP-style (our label list) vs. vision AI model on the new crops.
- [ ] Decide face-blur level (blob filter only vs. on-board face detector).

## Known limits
- Items under ~20 px (a cup far away) can't be named reliably by any model; a closer or angled camera helps most.
- Camera must stay fixed; re-take the empty reference if it moves or the furniture changes.
- Benchmark: a FOMO-sized detector runs ~270 ms on the emulated board, so on-board detection is fast enough if needed later.
