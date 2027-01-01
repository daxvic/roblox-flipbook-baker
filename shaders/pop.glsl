// Pop: a burst for something appearing or bursting open (a seed popping, a hatch, an unlock).
// One-shot, 16 frames at 30 fps, done by frame ~12. Layers back to front: 8 broad toon rays (outside the ring once
// it opens), an ink-outlined ring with a coloured rim, a core flash. Sizes on the ladder come from the emitter's
// Size. Confetti (studs, leaves) is its own particle layer in the game, not in this sheet.
#ifndef RAY_HOT
#define RAY_HOT vec3(1.0, 0.97, 0.78)
#endif
#ifndef RAY_MAIN
#define RAY_MAIN vec3(1.0, 0.84, 0.30)
#endif
#ifndef RAY_EDGE
#define RAY_EDGE vec3(1.0, 0.60, 0.16)
#endif
#ifndef RING
#define RING vec3(1.0, 1.0, 0.96)
#endif
#ifndef RIM
#define RIM vec3(0.50, 0.90, 0.38)
#endif
#ifndef FLASH
#define FLASH vec3(1.0, 1.0, 1.0)
#endif

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 P = cellUV(fragCoord);
    float px = cellPx();
    float t = iTime + 0.03;                                   // frame 1 already reads
    float r = length(P);
    vec4 acc = vec4(0.0);

    float ringK = life(t, 0.03, 0.09, 0.40);
    float ringR = mix(0.13, 0.31, easeOut((t - 0.03) / 0.32));            // rays must reach well past it
    float ringW = mix(0.05, 0.016, clamp((t - 0.05) / 0.32, 0.0, 1.0));

    // rays: broad wedges, pointed tip; hidden inside the ring once it has opened (no wheel spokes)
    float rayK = life(t, 0.0, 0.05, 0.42);
    float rays = 8.0;
    float a = mod(atan(P.y, P.x) + 0.5 * t + PI / rays, 2.0 * PI / rays) - PI / rays;
    float len = mix(0.20, 0.44, easeOut(t / 0.16));
    float halfW = mix(0.24, 0.12, clamp(t / 0.30, 0.0, 1.0));
    float w = halfW * (1.0 - smoothstep(len * 0.75, len, r));
    float dRay = (abs(a) - w) * r;
    float inLen = band(r - len, px);
    float insideRing = band(r - (ringR - ringW), px);                     // 1 inside the ring's hole
    float outside = 1.0 - insideRing * smoothstep(0.06, 0.10, t);         // rays fill the centre only at first
    float rk = inLen * rayK * outside;
    ink(acc, dRay, rk, px);
    over(acc, RAY_EDGE, band(dRay, px) * rk);
    over(acc, RAY_MAIN, band(dRay + 0.014, px) * rk);
    over(acc, RAY_HOT, band(dRay + 0.034, px) * rk);

    // ring over the rays: ink outline, coloured rim, white band
    float dRing = abs(r - ringR);
    ink(acc, dRing - ringW - 0.016, ringK, px);
    over(acc, RIM, band(dRing - ringW - 0.016, px) * ringK);
    over(acc, RING, band(dRing - ringW, px) * ringK);

    // core flash: big on frame 1, then shrinks away (opaque, so no grey veil) by frame 4
    float flashK = step(t, 0.12);
    float flashR = 0.21 * easeOut(t / 0.04) * (1.0 - smoothstep(0.04, 0.12, t));
    over(acc, mix(FLASH, RAY_MAIN, 0.4), band(r - flashR - 0.02, px) * flashK);
    over(acc, FLASH, band(r - flashR, px) * flashK);

    fragColor = acc * cellFade(r);
}
