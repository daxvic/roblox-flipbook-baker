// Gem burst: a faceted gem pops up spinning, a tilted ring sweeps out around it, then it shrinks away in sparks.
// One-shot. Bake with --pixel 64 --frames 16 (any fps: the timing follows the sheet's length).
// Drawn in units where the frame is 64 high. The gem and ring are on layer 0 (outlined in INK); the sparks are on
// layer 1, which the baker draws over them as bare light with no outline.
// Palette names: LIGHT MAIN SHADE RING SPARK (+ INK). Defines: SPARKS (how many, default 8).

const HEIGHT = 64;
const clamp01 = (x) => Math.min(1, Math.max(0, x));
const easeOut = (x) => 1 - (1 - clamp01(x)) ** 3;
const progress = (t, start, end) => clamp01((t - start) / (end - start));

export default ({ THREE, colors, defines, duration, aspect }) => {
  const scene = new THREE.Scene();
  const halfH = HEIGHT / 2;
  const camera = new THREE.OrthographicCamera(-halfH * aspect, halfH * aspect, halfH, -halfH, 1, 400);
  camera.position.set(0, 60, 180);
  camera.lookAt(0, 0, 0);

  // Each of the gem's faces has one flat colour, so its facets stay readable at pixel size.
  const gemShape = new THREE.OctahedronGeometry(13);
  const faceColors = [colors.LIGHT, colors.MAIN, colors.SHADE, colors.MAIN];
  const vertexColors = [];
  for (let vertex = 0; vertex < gemShape.attributes.position.count; vertex++) {
    const color = faceColors[Math.floor(vertex / 3) % faceColors.length];
    vertexColors.push(color.r, color.g, color.b);
  }
  gemShape.setAttribute("color", new THREE.Float32BufferAttribute(vertexColors, 3));
  const gem = new THREE.Mesh(gemShape, new THREE.MeshBasicMaterial({ vertexColors: true }));
  scene.add(gem);

  const ringMaterial = new THREE.MeshBasicMaterial({ color: colors.RING, side: THREE.DoubleSide });
  const ring = new THREE.Mesh(new THREE.BufferGeometry(), ringMaterial);
  ring.rotation.set(-Math.PI / 2, 0.25, 0);
  scene.add(ring);

  const sparkPlane = new THREE.Group(); // faces the camera, so the sparks fly in an even circle on screen
  sparkPlane.quaternion.copy(camera.quaternion);
  scene.add(sparkPlane);
  const sparkCount = Math.round(defines.SPARKS ?? 8);
  const sparkMaterial = new THREE.MeshBasicMaterial({ color: colors.SPARK });
  const sparks = Array.from({ length: sparkCount }, (_, i) => {
    const spark = new THREE.Mesh(new THREE.OctahedronGeometry(1), sparkMaterial);
    spark.layers.set(1);
    sparkPlane.add(spark);
    return { mesh: spark, angle: ((i + 0.5) / sparkCount) * 2 * Math.PI, reach: i % 2 ? 25 : 20 };
  });

  const update = (time) => {
    const t = time / duration;

    const popped = 0.55 + 0.6 * easeOut(t / 0.15) - 0.15 * progress(t, 0.15, 0.3);
    gem.scale.setScalar(Math.max(1e-3, popped * (1 - progress(t, 0.5, 0.75) ** 2)));
    gem.scale.y *= 1.25;
    gem.rotation.y = 0.4 + 3 * easeOut(t / 0.8);
    gem.visible = t < 0.75;

    const sweep = progress(t, 0.06, 0.55);
    const outer = 10 + 17 * easeOut(sweep);
    ring.visible = sweep > 0 && sweep < 1;
    ring.geometry.dispose();
    ring.geometry = new THREE.RingGeometry(outer - 5 * (1 - sweep), outer, 48);

    const flight = progress(t, 0.45, 0.95);
    for (const { mesh, angle, reach } of sparks) {
      const distance = 6 + (reach - 6) * easeOut(flight);
      mesh.visible = flight > 0 && flight < 1;
      mesh.position.set(Math.cos(angle) * distance, Math.sin(angle) * distance, 0);
      mesh.scale.setScalar(3 * (1 - flight) + 0.3);
    }
  };

  return { scene, camera, update };
};
