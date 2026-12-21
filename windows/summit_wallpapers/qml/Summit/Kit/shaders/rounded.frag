#version 440
// A picture in a rounded rectangle, with an optional border on its edge (Summit.Kit's ShadowedImage).
// The corners are a signed distance, smoothed over one device pixel.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4  qt_Matrix;
    float qt_Opacity;
    vec2  size;           // item size, logical px
    float radius;         // corner radius, logical px
    float borderWidth;    // logical px; 0 = none
    vec4  borderColor;    // straight (not premultiplied) RGBA
    vec2  cropScale;      // the share of the texture shown on each axis (PreserveAspectCrop)
    float dpr;            // device pixels per logical px
};
layout(binding = 1) uniform sampler2D source;

float roundBox(vec2 p, vec2 half_, float r) {
    vec2 q = abs(p) - half_ + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

void main() {
    vec2 p = (qt_TexCoord0 - 0.5) * size;
    float d = roundBox(p, size * 0.5, radius);
    float inside = clamp(0.5 - d * dpr, 0.0, 1.0);
    vec4 c = texture(source, (qt_TexCoord0 - 0.5) * cropScale + 0.5);
    if (borderWidth > 0.0) {
        float ring = inside - clamp(0.5 - (d + borderWidth) * dpr, 0.0, 1.0);
        vec4 b = vec4(borderColor.rgb * borderColor.a, borderColor.a) * ring;
        c = b + c * (1.0 - b.a);
    }
    fragColor = c * inside * qt_Opacity;
}
