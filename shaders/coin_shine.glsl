// Coin shine: the glint layer for money landing or a sale (also gems, any shiny reward).
// The coins themselves are their own particles in the game (a coin icon flying out); this sheet sits on top.
// One-shot, 16 frames at 30 fps, done by frame ~12. Layers: a puff ring, a big ink-outlined 4-point glint that
// snaps open and turns, two small glints a beat later.
#ifndef GLINT_HOT
#define GLINT_HOT vec3(1.0, 1.0, 0.92)
#endif
#ifndef GLINT_MAIN
#define GLINT_MAIN vec3(1.0, 0.85, 0.25)
#endif
#ifndef GLINT_EDGE
#define GLINT_EDGE vec3(0.95, 0.55, 0.10)
#endif
#ifndef PUFF
#define PUFF vec3(1.0, 0.93, 0.60)
#endif

mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

void glint(inout vec4 acc, vec2 p, float k, float size, float px) {
    k *= step(0.02, size);                                  // gone once tiny: no leftover ink dot
    float d = sdStar4(p, size, size * 0.26);
    ink(acc, d - 0.010, k, px);
    over(acc, GLINT_EDGE, band(d - 0.010, px) * k);
    over(acc, GLINT_MAIN, band(d, px) * k);
    over(acc, GLINT_HOT, band(d + 0.014, px) * band(length(p) - size * 0.45, px) * k);
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 P = cellUV(fragCoord);
    float px = cellPx();
    float t = iTime + 0.03;
    float r = length(P);
    vec4 acc = vec4(0.0);

    // puff ring behind (secondary layer: soft, no ink)
    float puffK = life(t, 0.0, 0.07, 0.30) * 0.8;
    float puffR = mix(0.12, 0.36, easeOut(t / 0.28));
    float puffW = mix(0.05, 0.012, clamp(t / 0.28, 0.0, 1.0));
    over(acc, PUFF, band(abs(r - puffR) - puffW, px) * puffK);

    // main glint: snaps open with overshoot, turns, then shrinks out by frame ~12
    float open = easeOut(t / 0.06) * (1.0 + 0.25 * life(t, 0.03, 0.08, 0.16));
    float mainSize = 0.34 * open * (1.0 - smoothstep(0.16, 0.40, t));
    glint(acc, rot(0.6 * t) * P, step(0.0, t), mainSize, px);

    // two small glints a beat later
    glint(acc, P - vec2(0.22, 0.19), 1.0, 0.12 * life(t, 0.06, 0.12, 0.32), px);
    glint(acc, P - vec2(-0.20, -0.21), 1.0, 0.10 * life(t, 0.10, 0.16, 0.36), px);

    fragColor = acc * cellFade(r);
}
