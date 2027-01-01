// Shared helpers for flipbook shaders (included by bake_flipbook.py before each shader in this folder).
// Style: chunky toon shapes, flat colour bands with crisp edges; output premultiplied RGBA.

const float PI = 3.14159265;

#ifndef INK
#define INK vec3(0.169, 0.106, 0.071)       // outline ink: dark warm brown, never black
#endif
#ifndef INK_W
#define INK_W 0.0                             // outline width in cell units; default none,
                                              // --define INK_W=0.014 for a ~3.5 px ink outline
#endif

// 1 inside (d < 0), 0 outside, anti-aliased over px
float band(float d, float px) { return clamp(0.5 - d / px, 0.0, 1.0); }

float easeOut(float x) { x = clamp(x, 0.0, 1.0); return 1.0 - pow(1.0 - x, 3.0); }

// 0 at a, 1 at peak, 0 at b: peak early, smooth fade (never a linear ramp)
float life(float t, float a, float peak, float b) {
    return smoothstep(a, peak, t) * (1.0 - smoothstep(peak, b, t));
}

// paint col with coverage a over the premultiplied accumulator
void over(inout vec4 acc, vec3 col, float a) { acc = vec4(col * a, a) + acc * (1.0 - a); }

// ink outline around a shape with distance d (paint it before the shape's own bands)
void ink(inout vec4 acc, float d, float k, float px) {
    if (INK_W > 0.0) over(acc, INK, band(d - INK_W, px) * k);
}

// centred coordinates: -0.5..0.5 vertically, and the anti-alias width in those units
vec2 cellUV(vec2 fragCoord) { return (fragCoord - 0.5 * iResolution.xy) / iResolution.y; }
float cellPx() { return 1.5 / iResolution.y; }

// distance to a 4-point star (thin cross with a diamond core); r = arm length, w = arm half-width at the centre
float sdStar4(vec2 p, float r, float w) {
    p = abs(p);
    if (p.y > p.x) p = p.yx;                       // fold to one arm along +x
    float t = clamp(p.x / r, 0.0, 1.0);
    float halfW = w * (1.0 - t);                     // tapers to a point
    return max(p.y - halfW, p.x - r) * 0.7;
}

// distance to a spiky star with n points, outer radius ro, inner radius ri
float sdSpiky(vec2 p, float n, float ro, float ri) {
    float seg = PI / n;
    float a = mod(atan(p.y, p.x) + seg, 2.0 * seg) - seg;   // angle within one point's slice
    vec2 q = length(p) * vec2(cos(a), abs(sin(a)));
    vec2 tip = vec2(ro, 0.0), valley = ri * vec2(cos(seg), sin(seg));
    vec2 e = valley - tip, w = q - tip;
    float side = e.x * w.y - e.y * w.x;                       // >0 on the centre's side of the edge
    vec2 h = w - e * clamp(dot(w, e) / dot(e, e), 0.0, 1.0);
    return -length(h) * sign(side);
}

// keep everything inside its cell
float cellFade(float r) { return 1.0 - smoothstep(0.44, 0.475, r); }   // zero before the 4 px border
