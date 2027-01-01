// Sparkle loop: a twinkle on something ready (a ripe crop, a full collector, a claimable reward).
// Loop, 16 frames at 30 fps (bake with --loop). Three chunky ink-outlined twinkles, a third of a period apart; each
// snaps up in ~2 frames and shrinks out over ~6, so one is always showing. Secondary layer: smaller than any burst.
#ifndef TWINKLE_HOT
#define TWINKLE_HOT vec3(1.0, 1.0, 0.95)
#endif
#ifndef TWINKLE_MAIN
#define TWINKLE_MAIN vec3(1.0, 0.92, 0.45)
#endif
#ifndef TWINKLE_EDGE
#define TWINKLE_EDGE vec3(0.98, 0.70, 0.20)
#endif

// 0 at the start and end of each period (an exact loop): fast rise, slower shrink, rest
float twinkleCurve(float phase) {
    float f = fract(phase);
    return smoothstep(0.0, 0.12, f) * (1.0 - smoothstep(0.14, 0.55, f));
}

void twinkle(inout vec4 acc, vec2 p, float phase, float size, float px) {
    float sz = size * twinkleCurve(phase);
    float k = step(0.02, sz);
    float d = sdStar4(p, sz, sz * 0.30);
    ink(acc, d - 0.008, k, px);
    over(acc, TWINKLE_EDGE, band(d - 0.008, px) * k);
    over(acc, TWINKLE_MAIN, band(d, px) * k);
    over(acc, TWINKLE_HOT, band(d + 0.012, px) * band(length(p) - sz * 0.35, px) * k);
}

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 P = cellUV(fragCoord);
    float px = cellPx();
    float u = iTime / iDuration;                                    // 0..1 over one loop
    vec4 acc = vec4(0.0);
    twinkle(acc, P - vec2(-0.14, 0.13), u + 0.00, 0.24, px);
    twinkle(acc, P - vec2(0.17, 0.10), u + 0.67, 0.19, px);
    twinkle(acc, P - vec2(0.02, -0.17), u + 0.33, 0.21, px);
    fragColor = acc * cellFade(length(P));
}
