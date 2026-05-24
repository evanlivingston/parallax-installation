#version 330 core

in vec3 in_position;
in vec3 in_normal;
in vec3 in_color;

uniform mat4 proj;
uniform mat4 view;
uniform mat4 model;

out vec3 v_normal;
out vec3 v_color;
out vec3 v_world_pos;

void main() {
    vec4 world_pos = model * vec4(in_position, 1.0);
    v_world_pos = world_pos.xyz;
    v_normal = mat3(transpose(inverse(model))) * in_normal;
    v_color = in_color;
    gl_Position = proj * view * world_pos;
}
