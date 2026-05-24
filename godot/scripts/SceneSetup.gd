extends Node3D

func _ready() -> void:
	_force_shadows(self)
	_fix_bust_material()

func _fix_bust_material() -> void:
	# The GLB uses specularGlossiness PBR which Godot misreads as dark metal.
	# Override with the raw diffuse + normal textures and stone-like settings.
	var diffuse := load("res://assets/bust_diffuse.jpg") as Texture2D
	var normal  := load("res://assets/bust_normal.png")  as Texture2D

	var mat := StandardMaterial3D.new()
	mat.albedo_texture          = diffuse
	mat.normal_enabled          = true
	mat.normal_texture          = normal
	mat.normal_scale            = 1.0
	mat.metallic                = 0.0
	mat.roughness               = 0.75

	_apply_material($Bust, mat)

func _apply_material(node: Node, mat: StandardMaterial3D) -> void:
	if node is MeshInstance3D:
		for i in node.get_surface_override_material_count():
			node.set_surface_override_material(i, mat)
	for child in node.get_children():
		_apply_material(child, mat)

func _force_shadows(node: Node) -> void:
	if node is MeshInstance3D:
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	for child in node.get_children():
		_force_shadows(child)
