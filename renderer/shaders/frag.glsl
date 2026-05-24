#version 330 core

in vec3 v_normal;
in vec3 v_color;
in vec3 v_world_pos;

uniform vec3 eye_pos;      // viewer eye position (world space)

out vec4 frag_color;

void main() {
    vec3 N = normalize(v_normal);

    // Two lights: one warm key light, one cool fill
    vec3 key_dir  = normalize(vec3(1.0, 1.5, 2.0));
    vec3 fill_dir = normalize(vec3(-1.5, 0.5, 1.0));
    vec3 eye_dir  = normalize(eye_pos - v_world_pos);

    float diff_key  = max(dot(N, key_dir),  0.0);
    float diff_fill = max(dot(N, fill_dir), 0.0) * 0.4;

    // Blinn-Phong specular
    vec3 halfway  = normalize(key_dir + eye_dir);
    float spec    = pow(max(dot(N, halfway), 0.0), 64.0) * 0.6;

    // Rim light from the viewer direction (contact with dark edges)
    float rim = 1.0 - max(dot(N, eye_dir), 0.0);
    rim = pow(rim, 3.0) * 0.3;

    vec3 ambient = v_color * 0.08;
    vec3 diffuse = v_color * (diff_key + diff_fill);
    vec3 specular = vec3(1.0) * spec;
    vec3 rim_col  = v_color * rim;

    vec3 result = ambient + diffuse + specular + rim_col;

    // Subtle depth-based fog so background objects recede
    float depth = length(v_world_pos - eye_pos);
    float fog = exp(-depth * 0.08);
    vec3 fog_color = vec3(0.02, 0.02, 0.04);
    result = mix(fog_color, result, fog);

    frag_color = vec4(result, 1.0);
}
