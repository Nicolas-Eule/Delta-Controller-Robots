# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Sombreado de los robots en el visor 3D. El canal alfa del color indica el acabado (ver robot_shapes): pintura, metal o goma."""
_VERT_NEW = """
uniform mat4 u_mvp;
uniform mat3 u_normal;
attribute vec4 a_position;
attribute vec3 a_normal;
attribute vec4 a_color;
varying vec4 v_color;
varying vec3 v_normal;
void main() {
    v_normal = normalize(u_normal * a_normal);
    v_color = a_color;
    gl_Position = u_mvp * a_position;
}
"""
_VERT_OLD = """
varying vec4 v_color;
varying vec3 v_normal;
void main() {
    v_normal = normalize(gl_NormalMatrix * gl_Normal);
    v_color = gl_Color;
    gl_Position = ftransform();
}
"""
_FRAG = """
#ifdef GL_ES
precision mediump float;
#endif
varying vec4 v_color;
varying vec3 v_normal;
void main() {
    vec3 n = normalize(v_normal);
    vec3 key = normalize(vec3(-0.45, 0.75, 0.62));
    vec3 fill = normalize(vec3(0.85, 0.10, 0.45));
    float sky = 0.5 + 0.5 * n.y;
    float d = max(dot(n, key), 0.0);
    float f = max(dot(n, fill), 0.0);
    float s = max(dot(n, normalize(key + vec3(0.0, 0.0, 1.0))), 0.0);
    float paint = step(0.8, v_color.a);
    float metal = step(0.45, v_color.a) * (1.0 - paint);
    vec3 rgb = v_color.rgb * (0.36 + 0.18 * sky + 0.42 * d + 0.18 * f + 0.14 * max(n.z, 0.0));
    rgb += paint * (0.26 * pow(s, 42.0) + 0.05 * pow(s, 8.0));
    rgb += metal * v_color.rgb * (0.40 * pow(s, 14.0) + 0.22 * smoothstep(0.25, 0.75, n.y) - 0.12 * smoothstep(-0.1, -0.7, n.y));
    rgb += (1.0 - paint - metal) * 0.10 * pow(s, 10.0);
    rgb += 0.07 * pow(1.0 - clamp(n.z, 0.0, 1.0), 3.0);
    gl_FragColor = vec4(clamp(rgb, 0.0, 1.0), 1.0);
}
"""


def robot_shader():
    """Sombreado de los robots (luz principal, relleno, cielo y brillo según el material) para pyqtgraph 0.13 y 0.14."""
    from pyqtgraph.opengl import shaders as sh
    if "robot_industrial" not in sh.ShaderProgram.names:
        new = "a_position" in sh.getShaderProgram("shaded").shaders[0].code
        sh.ShaderProgram("robot_industrial", [sh.VertexShader(_VERT_NEW if new else _VERT_OLD), sh.FragmentShader(_FRAG)])
    return "robot_industrial"
