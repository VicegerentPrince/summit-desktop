#version 440

// A wall of glass with one pane for each picture still to come, and one light passing over all of them. The wall is
// a single quad: which pane a pixel belongs to follows from the grid's own numbers. A pane is the gallery's glass
// (glass.frag) in small: frosted in the middle, clear and bending at its rim, with a hairline of light on the edge.

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4  qt_Matrix;
    float qt_Opacity;
    vec2  size;              // the wall, in px
    vec2  origin;            // where its first pane begins, in px
    vec2  cell;              // from one pane to the next, in px
    vec2  pane;              // one pane, in px
    float radius;            // its corners, in px
    float columns;
    float count;             // how many panes there are
    float bevel;             // width of the bending rim, in px
    float bend;              // how far it bends, in px
    float veil;              // -1..1 the glass darkens or brightens what is behind it
    float frostLod;          // mip level of the frosted middle
    vec2  frostSpread;       // scene UV between the frost taps
    vec2  uvOffset;          // the wall's place in the scene
    vec2  uvScale;
    float light;             // 0..1 how far the light has come
    float glow;              // 0..1 how strong it is
    float appear;            // 0..1 the panes come up one after the other
    float px;                // one pixel of the screen
};

layout(binding = 1) uniform sampler2D scene;

// Nine taps, one texel of the mip level apart and weighted 1-2-1 both ways: smooth, without the level's squares.
// BLUR 1 is the frosted middle, 0 is clear.
vec3 behind(vec2 at, float blur) {
    vec2 uv = uvOffset + at / size * uvScale;
    vec2 s = frostSpread * blur;
    float lod = frostLod * blur;
    vec3 c = vec3(0.0);
    for (int y = -1; y <= 1; ++y)
        for (int x = -1; x <= 1; ++x)
            c += float((2 - x * x) * (2 - y * y)) * textureLod(scene, clamp(uv + vec2(x, y) * s, 0.0, 1.0), lod).rgb;
    return c / 16.0;
}

void main() {
    vec2 at = qt_TexCoord0 * size;
    vec2 k = floor((at - origin) / cell);
    if (k.x < 0.0 || k.y < 0.0 || k.x >= columns || k.y * columns + k.x >= count) {
        fragColor = vec4(0.0);
        return;
    }
    vec2 middle = origin + k * cell + pane * 0.5;
    vec2 p = at - middle;

    // --- coming up: from the top left, each a little after the one before
    float turn = clamp(dot(middle / size, vec2(0.5)), 0.0, 1.0);
    float up = clamp(appear * 1.7 - turn * 0.7, 0.0, 1.0);
    up = up * up * (3.0 - 2.0 * up);

    // --- the rounded rectangle: distance to its edge, and which way the edge faces
    vec2 b = pane * 0.5 - 0.8 - 7.0 * (1.0 - up);        // a hair smaller than its picture, which hides all of it
    float r = min(radius, min(b.x, b.y));
    vec2 q = abs(p) - b + r;
    float d;
    vec2 n;
    if (q.x > 0.0 && q.y > 0.0) { float l = length(q); d = l - r; n = q / max(l, 1e-3); }
    else { d = max(q.x, q.y) - r; n = q.x > q.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0); }
    n *= vec2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0);
    float mask = up * (1.0 - smoothstep(-0.6 * px, 0.6 * px, d));
    if (mask <= 0.0) { fragColor = vec4(0.0); return; }
    float depth = max(-d, 0.0);

    // --- the lens: x is 1 on the edge and 0 where the rim meets the flat middle
    float x = 1.0 - clamp(depth / bevel, 0.0, 1.0);
    float s = pow(x, 1.6), s2 = s * s, s4 = s2 * s2;
    vec2 shift = -n * s * (0.42 + 0.95 * s4 * s4) * bend;
    vec3 col = behind(middle + p * 0.94 + shift, 1.0 - 0.65 * smoothstep(0.3, 0.95, x));

    float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
    col = clamp(mix(vec3(luma), col, 1.3), 0.0, 1.0);
    col = veil < 0.0 ? col * (1.0 + veil) : mix(col, vec3(1.0), veil);
    col += 0.022 * (-p.y / b.y);                                     // a little lighter towards the top

    // --- the light of the room, from the top left
    float facing = dot(n, vec2(-0.62, -0.78));
    float edge = exp(-max(depth - 0.35, 0.0) / 0.8);
    float lit = 0.22 + 0.5 * pow(max(facing, 0.0), 4.0) + 0.3 * pow(max(-facing, 0.0), 4.0);
    col *= 1.0 - 0.10 * smoothstep(0.35, 0.7, x) * (1.0 - smoothstep(0.82, 0.97, x)) * max(-facing, 0.0);
    col = mix(col, vec3(1.0, 0.99, 0.975), edge * lit * 0.5);

    // --- the light passing by: a soft band that leans, and lights up the edges that face it before and after
    const vec2 way = vec2(0.94, 0.342);
    float reach = 90.0 + 0.16 * size.x, whole = dot(size, way);
    float now = mix(-1.5 * reach, whole + 1.5 * reach, light);
    float from = (dot(at, way) - now) / reach;
    float side = clamp((now - dot(middle, way)) / (0.5 * pane.x), -1.0, 1.0);
    vec3 off = vec3(from) + vec3(0.05, 0.0, -0.05) * (1.0 + 2.0 * x), band = exp(-2.0 * off * off);
    float rim = edge * (0.35 + 0.65 * max(dot(n, way * side), 0.0));
    vec3 passing = band * (0.14 + 0.08 * exp(-60.0 * (from - 0.22) * (from - 0.22))) + exp(-0.9 * from * from) * rim * 0.9;
    col = 1.0 - (1.0 - clamp(col, 0.0, 1.0)) * (1.0 - glow * min(passing, 1.0));      // never burnt out

    col += (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;      // no banding
    fragColor = vec4(clamp(col, 0.0, 1.0) * mask, mask) * qt_Opacity;
}
