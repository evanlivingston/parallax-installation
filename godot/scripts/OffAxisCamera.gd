## Attach to your Camera3D node.
##
## SETUP:
##   1. Position the camera at the expected viewer location - its Z distance
##      from the origin (screen plane Z=0) is the physical viewing distance.
##      e.g. camera at Z=2.0 means viewer stands 2m from the screen.
##   2. Place scene objects so the front face of the subject is at Z=0.
##      Objects behind Z=0 get depth parallax (correct). Z=0 objects are anchored.
##   3. Run the tracker:
##      cd ~/tracking && source .venv/bin/activate && python headless.py
@tool
extends Camera3D

## Diagonal size of your display panel in inches (the number on the box)
@export var screen_size_inches: float = 32.0

## Screen aspect ratio - 1.778 for 16:9
@export var screen_aspect: float = 1.778

## Scale head tracking [0..1]. 1.0 is physically correct and most convincing.
## Values below 1.0 cause a vestibular-visual conflict that feels like swimming.
@export var tracking_scale: float = 1.0

## Tracking smoothing [0..1]. Python already smooths before sending,
## so 1.0 (no additional smoothing) is correct. Lower only if jittery.
@export var lerp_speed: float = 1.0

## Flip if parallax feels backwards
@export var flip_x: bool = true
@export var flip_y: bool = false

## UDP port (must match headless.py --port)
@export var udp_port: int = 9876

## Editor only: simulate a head offset to preview the parallax effect
@export var editor_preview_offset: Vector2 = Vector2.ZERO

var _base:    Vector3
var _tracked: Vector2
var _udp := PacketPeerUDP.new()

func _ready() -> void:
	_base    = global_position
	_tracked = Vector2.ZERO
	if Engine.is_editor_hint():
		return
	_udp.bind(udp_port)
	print("[OffAxisCamera] base: %s  (viewer distance: %.2fm)" % [_base, _base.z])

func _process(_delta: float) -> void:
	if Engine.is_editor_hint():
		_base = global_position
		var preview_eye := global_position + Vector3(editor_preview_offset.x, editor_preview_offset.y, 0.0)
		_apply_off_axis(preview_eye)
		return

	_read_udp()
	var eye := Vector3(_base.x + _tracked.x, _base.y + _tracked.y, _base.z)
	global_position = eye
	_apply_off_axis(eye)

func _unhandled_input(event: InputEvent) -> void:
	if Engine.is_editor_hint() or not event is InputEventKey or not event.pressed:
		return
	match event.keycode:
		KEY_ESCAPE: get_tree().quit()
		KEY_P:      print("[OffAxisCamera] position: %s" % global_position)

func _read_udp() -> void:
	while _udp.get_available_packet_count() > 0:
		var raw := _udp.get_packet().get_string_from_utf8()
		var msg  = JSON.parse_string(raw)
		if msg == null:
			continue
		if msg.get("active", false):
			var tx := float(msg.get("x", 0.0)) * (-1.0 if flip_x else 1.0) * tracking_scale
			var ty := float(msg.get("y", 0.0)) * (-1.0 if flip_y else 1.0) * tracking_scale
			_tracked = _tracked.lerp(Vector2(tx, ty), lerp_speed)
		else:
			_tracked = _tracked.lerp(Vector2.ZERO, lerp_speed)

func _screen_size_m() -> Vector2:
	var diag_m := screen_size_inches * 0.0254
	var h      := diag_m / sqrt(screen_aspect * screen_aspect + 1.0)
	return Vector2(h * screen_aspect, h)

func _apply_off_axis(eye: Vector3) -> void:
	if not is_inside_tree() or get_viewport() == null:
		return
	var screen := _screen_size_m()

	# ez = camera's Z = physical distance from viewer to screen (Z=0 plane).
	# This is NOT a tunable parameter - it is the camera's actual Z position.
	# Objects at depth ez from the camera (i.e. world Z=0) are perfectly anchored.
	var ez     := maxf(eye.z, 0.05)

	var vp     := get_viewport().get_visible_rect().size
	var vp_asp := vp.x / vp.y if vp.y > 0.0 else screen_aspect

	var s: float
	if vp_asp >= screen_aspect:
		s = near * screen.y / ez
	else:
		s = near * screen.x / (ez * vp_asp)

	var offset := Vector2(-near * eye.x / ez, -near * eye.y / ez)

	RenderingServer.camera_set_frustum(get_camera_rid(), s, offset, near, far)
