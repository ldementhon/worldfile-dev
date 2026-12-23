import {
  AnimationMixer, CircleGeometry, DirectionalLight, GLTFLoader, Group,
  HemisphereLight, Mesh, MeshBasicMaterial, OrthographicCamera, Plane,
  Scene, Vector3, WebGLRenderer
} from './vendor/three-0.184.0.js';

// The backdrop uses 100 drawing units per meter, with the ground at row 248.
const width = 2.6;
const height = 2.9;
const ground = .42;
const period = 1.68;

// Align hip pivots at the crossing. Show the original courier's opposite
// side so the bag doesn't obscure its tail.
const poses = [
  { hip: 0, mirror: -1 },
  { hip: .21 },
  { hip: .22 },
  { hip: .31 },
  { hip: .12 }
];

export async function createStage(layer, context, urls) {
  const canvas = context.canvas;
  const terrain = layer.querySelector('.terrain');
  const seam = layer.querySelector('.seam');
  const renderer = new WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  renderer.localClippingEnabled = true;
  const scene = new Scene();
  const camera = new OrthographicCamera(0, 1, height - ground, -ground, .1, 20);
  camera.position.z = 7;
  scene.add(new HemisphereLight(0xfffaff, 0xffecdd, 1.85));
  function light(x, y, z, color, power) {
    const sun = new DirectionalLight(color, power);
    sun.position.set(x, y, z);
    scene.add(sun);
  }
  light(-3, 5, 4, 0xfff5eb, 2.1);
  light(1, 2, -3, 0xddeaff, 2.4);
  light(4, 1, 3, 0xe9f0ff, .7);

  const loader = new GLTFLoader();
  const disc = new CircleGeometry(1, 36);
  const cast = await Promise.all(urls.map(async (url, i) => {
    const { scene: model, animations } = await loader.loadAsync(url);
    const mixer = new AnimationMixer(model);
    const walk = animations.find(clip => clip.name === 'walk');
    const action = mixer.clipAction(walk);
    const planes = [new Plane(new Vector3(1, 0, 0)), new Plane(new Vector3(-1, 0, 0))];
    model.traverse(obj => {
      if (obj.isMesh) obj.material.clippingPlanes = planes;
    });
    const runner = new Group();
    runner.add(model);
    model.scale.x = poses[i].mirror ?? 1;
    const shadow = new Mesh(disc, new MeshBasicMaterial({
      color: 0x253348, transparent: true, depthWrite: false, clippingPlanes: planes
    }));
    scene.add(runner, shadow);
    return { model, runner, shadow, planes, mixer, action, duration: walk.duration };
  }));

  let zones, left;
  function resize() {
    zones = Number(getComputedStyle(layer.parentElement).getPropertyValue('--zones'));
    // Keep the ink contour legible on 1× displays and cap the mobile fill rate.
    const ratio = Math.min(2, Math.max(1.5, window.devicePixelRatio));
    if (canvas.width !== Math.floor(layer.clientWidth * ratio) || canvas.height !== Math.floor(layer.clientHeight * ratio)) {
      renderer.setDrawingBufferSize(layer.clientWidth, layer.clientHeight, ratio);
    }
  }

  function zoneAt(fraction) {
    return Math.floor(left + fraction * zones + cast.length) % cast.length;
  }

  // A single stride clock drives both sides of a gateway. Slow the legs on the
  // airborne beat so the push-off and landing line up across different clips.
  function draw(seconds, selected) {
    const inspecting = selected !== null;
    const progress = inspecting ? selected + .5 : (.47 + seconds / period) % cast.length;
    const near = Math.round(progress);
    const distance = progress - near;
    const beat = Math.sin(2 * Math.PI * progress);
    const phase = (.25 + 2 * progress - .08 * beat) % 1;
    const hop = inspecting ? 0 : Math.max(0, 1 - (distance / .17) ** 2);
    const follow = zones < cast.length && !inspecting;
    left = follow ? progress - zones / 2 - .1 * beat : 0;
    if (inspecting) left = Math.round(selected * (cast.length - zones) / (cast.length - 1));
    camera.left = left * width;
    camera.right = (left + zones) * width;
    camera.updateProjectionMatrix();
    const scroll = (left + cast.length) % cast.length;
    terrain.style.transform = 'translateX(' + (-50 * scroll / cast.length) + '%)';
    seam.style.left = 100 * (near - left) / zones + '%';
    seam.style.opacity = Math.max(0, 1 - Math.abs(distance) * 3);

    cast.forEach(({ model, runner, shadow, planes, mixer, action, duration }, i) => {
      // Reuse each model at the nearest occurrence of its zone. At the end of
      // the strip the voxel tail exits right while the faceted nose enters left.
      const lap = Math.round((progress - i - .5) / cast.length) * cast.length;
      const start = i + (follow ? lap : 0);
      const x = inspecting ? start + .5 : progress - (follow ? 0 : lap);
      runner.visible = shadow.visible = inspecting ? start >= left && start < left + zones :
        x > start - .45 && x < start + 1.5;
      if (!runner.visible) return;
      planes[0].constant = -start * width;
      planes[1].constant = (start + 1) * width;
      if (inspecting) {
        action.stop();
      } else {
        action.play();
        mixer.setTime(phase * duration);
      }
      model.rotation.y = inspecting ? .55 : 1;
      model.position.x = inspecting ? -.07 : -poses[i].hip;
      runner.position.set(x * width, .31 * hop, 0);
      runner.rotation.set(.075, 0, -.1 * Math.sin(Math.PI * distance / .17) * hop);
      shadow.position.set(x * width, -.015, -2);
      shadow.scale.set(.46 - .14 * hop, .063 - .016 * hop, 1);
      shadow.material.opacity = .17 - .085 * hop;
    });
    renderer.render(scene, camera);
    return Math.floor(progress);
  }
  return { draw, resize, zoneAt };
}
