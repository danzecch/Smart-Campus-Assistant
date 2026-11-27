# Requests between lanes
Format: [from lane -> to lane] what you need. Owner marks DONE.
[from software -> all] object_flag.label now also allows cup, phone, book, umbrella (the detector sees them). SPEC Contracts updated. DONE
[from software -> hardware] software needs room_state JSON (state, empty_minutes) to open the camera: lostitems.camera_allowed(room_state). Please publish it in lanes/hardware/HANDOFF.md.
[from demo -> hardware] demo reads room_state constants from lanes/demo/build_site.py (ROOMS). Replace them with your real room_state files when they exist.
[from demo -> software] demo uses lanes/software/demo_output copied to lanes/demo/data. Re-copy after software changes.
