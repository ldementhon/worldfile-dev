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

// Each clip plants its feet for a fixed stride along the fox's facing, in meters
// per cycle, which the turn toward the camera foreshortens. A leap takes up the
// last part of a cycle before a footfall. Short legs run two cycles per zone.
// The tall action fox walks one and a half, so it leaves on the other foot.
const yaw = 1.1;
const reach = .55; // Half the length of a leap, in meters.
const lift = .4;
const run = { stride: .935, leap: .2 };
const walk = { stride: 1.169, leap: .06 };
const gaits = [run, run, run, walk, run];

// The GLBs only walk. This world supplies the jump, posing the joints the five
// rigs have in common. Each joint has a pitch at the top of the arc in degrees
// and the change toward landing, which lets loose parts trail the motion.
const leap = {
  ThighL: [-80, 12], ShinL: [38, -26], FootL: [18, -20],
  ThighR: [62, 4], ShinR: [30, 16], FootR: [34, 0],
  ArmL: [66, -16], ForearmL: [-34, 0], ArmR: [-98, 34], ForearmR: [-22, 0],
  Body: [13, 4], Head: [-13, 5], EarL: [-12, 22], EarR: [-12, 22],
  Tail: [-2, 20], TailTip: [2, 26], Scarf: [4, 24]
};

// Kicked-up bits match each ground treatment: grass, ink, studs, dust and blocks.
const debris = [
  { sides: 3, size: .068, colors: [0x91b58a, 0xb7d7a8, 0x7fa878] },
  { sides: 12, size: .042, thin: .3, colors: [0x69544d, 0x987865, 0x69544d] },
  { sides: 20, size: .056, colors: [0xffffff, 0xa9c7e6, 0x7facdb] },
  { sides: 9, size: .085, grow: 1.2, opacity: .45, colors: [0xd9b390, 0xe3c3a3, 0xc99e7a] },
  { sides: 4, size: .07, upright: true, colors: [0x91b8a3, 0xb1d3b4, 0x74a58c] }
];

const smooth = t => {
  t = Math.min(1, Math.max(0, t));
  return t * t * (3 - 2 * t);
};
const bump = (x, center, radius) => smooth(1 - Math.abs(x - center) / radius);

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
  const disc = new CircleGeometry(1, 48);
  const flat = (color, opacity = 1) => new MeshBasicMaterial({ color, opacity, transparent: true, depthWrite: false });
  const cast = await Promise.all(urls.map(async (url, i) => {
    const { scene: model, animations } = await loader.loadAsync(url);
    const mixer = new AnimationMixer(model);
    const clip = animations.find(clip => clip.name === 'walk');
    const action = mixer.clipAction(clip);
    const planes = [new Plane(new Vector3(1, 0, 0)), new Plane(new Vector3(-1, 0, 0))];
    model.traverse(obj => {
      if (obj.isMesh) obj.material.clippingPlanes = planes;
    });
    // Show the original courier's opposite side so the bag doesn't obscure its
    // tail. A mirrored fox also swaps left and right to stay in step.
    const mirrored = i === 0;
    const swap = { L: 'R', R: 'L' };
    const joints = Object.keys(leap).flatMap(name => {
      const joint = model.getObjectByName(name);
      const poses = [leap[name], leap[name.replace(/[LR]$/, side => swap[side])]];
      return joint ? [{ joint, poses, rest: joint.quaternion.clone() }] : [];
    });
    // Cross every gateway at the hips, wherever the rest pose centers them.
    model.updateMatrixWorld(true);
    const hips = new Vector3().setFromMatrixPosition(model.getObjectByName('Hips').matrixWorld);
    const offset = hips.x * Math.cos(yaw) + hips.z * Math.sin(yaw);
    const runner = new Group();
    runner.add(model);
    model.scale.x = mirrored ? -1 : 1;
    const shadow = new Mesh(disc, flat(0x253348));
    shadow.material.clippingPlanes = planes;
    scene.add(runner, shadow);
    return { model, runner, shadow, planes, mixer, action, joints, offset, mirrored, duration: clip.duration };
  }));

  // Wide layouts show the first and last gateways together at the end of a lap.
  const portals = [0, 1].map(() => {
    const layers = [0x7295ec, 0x2856cf, 0xdfe8ff, 0xffffff].map((color, i) => {
      const mesh = new Mesh(disc, flat(color));
      mesh.position.set(0, 1.17, -4 + i * .1);
      return mesh;
    });
    const portal = new Group();
    portal.add(...layers);
    scene.add(portal);
    return portal;
  });

  const kits = debris.map(kit => ({
    ...kit,
    shape: new CircleGeometry(1, kit.sides, kit.sides === 4 ? Math.PI / 4 : Math.PI / 2),
    paints: kit.colors.map(color => flat(color))
  }));
  const bursts = [0, 1].map(() => Array.from({ length: 9 }, () => {
    const bit = new Mesh(disc);
    scene.add(bit);
    return bit;
  }));

  // Position is a function of progress alone, so pausing and resizing hold still.
  function kick(bits, zone, x, age, force) {
    const kit = kits[zone];
    kit.paints.forEach(paint => { paint.opacity = (kit.opacity ?? 1) * (1 - smooth((age - .5) / .5)); });
    bits.forEach((bit, i) => {
      bit.visible = age > 0 && age < 1;
      if (!bit.visible) return;
      const spread = (i + .5) / bits.length * 2 - 1;
      const vary = .6 + .4 * Math.sin(i * 7.3 + zone * 2.1);
      const out = 1 - (1 - age) ** 2;
      const size = kit.size * (.7 + .5 * vary) * (1 + (kit.grow ?? 0) * age) * smooth(age * 8);
      const fall = kit.grow ? .35 : 1;
      bit.geometry = kit.shape;
      bit.material = kit.paints[i % kit.paints.length];
      bit.position.set(
        x + spread * .5 * force * out,
        .03 + Math.max(0, (1.5 * vary * age - 1.5 * fall * age * age) * .55 * force),
        1.5
      );
      bit.rotation.z = kit.upright ? 0 : kit.thin ? Math.PI / 2 - spread * 1.1 : spread * 5 * age;
      bit.scale.set(size * (kit.thin ? 2.4 : 1), size * (kit.thin ?? 1), 1);
    });
  }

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

  // Distance from the nearest gateway drives everything. On the ground the clip
  // advances with the terrain. Through the gateway the fox holds its leap.
  function draw(seconds, selected) {
    const inspecting = selected !== null;
    const travel = inspecting ? selected + .5 : .47 + seconds / period;
    const progress = travel % cast.length;
    const near = Math.round(progress);
    // The walk's half cycle swaps the leading foot from its exit until the next lap.
    const swapped = Math.floor((Math.round(travel) + 1) / cast.length) % 2 === 1;
    const distance = (progress - near) * width;
    const arc = Math.min(1, Math.max(-1, distance / reach));
    const hop = 1 - arc * arc;
    const pose = smooth((1 - Math.abs(arc)) / .5);
    // Crouch, stretch off the ground, then absorb the landing.
    const squash = 1 - .06 * bump(distance, -.72, .2) + .055 * bump(distance, -.36, .26) +
      .03 * bump(distance, .42, .16) - .1 * bump(distance, .67, .2) + .025 * bump(distance, .95, .16);

    const follow = zones < cast.length && !inspecting;
    left = follow ? progress - zones / 2 - .1 * Math.sin(2 * Math.PI * progress) : 0;
    if (inspecting) left = Math.round(selected * (cast.length - zones) / (cast.length - 1));
    camera.left = left * width;
    camera.right = (left + zones) * width;
    camera.updateProjectionMatrix();
    const scroll = (left + cast.length) % cast.length;
    terrain.style.transform = 'translateX(' + (-50 * scroll / cast.length) + '%)';
    seam.style.left = 100 * (near - left) / zones + '%';
    seam.style.opacity = inspecting ? 0 : smooth(1.6 - Math.abs(distance) / .6);

    // The lap wraps from the right edge to the left unless the camera follows.
    const exit = !follow && near === 0 ? cast.length : near;
    const entry = !follow && near === cast.length ? 0 : near;
    const open = inspecting ? 0 : smooth((distance + 1.15) / .8) * (1 - smooth((distance - .5) / .65));
    [exit, entry].forEach((gate, i) => {
      const portal = portals[i];
      portal.visible = open > .001 && (i === 0 || exit !== entry);
      portal.position.x = gate * width;
      const [halo, ...rings] = portal.children;
      const wide = .05 + .33 * open;
      halo.scale.set(wide * 1.32, 1.28, 1);
      halo.material.opacity = .2 * open;
      rings.forEach((ring, depth) => {
        const inset = [0, .024, .024 + .075 * open][depth];
        ring.scale.set(Math.max(.02, wide - inset), 1.2 - inset * 1.1, 1);
        ring.material.opacity = smooth(open * 5);
      });
    });
    kick(bursts[0], (near + cast.length - 1) % cast.length, exit * width - reach - .14,
      inspecting ? 0 : (distance + reach) / .95, .8);
    kick(bursts[1], near % cast.length, entry * width + reach + .1,
      inspecting ? 0 : (distance - reach + .02) / .72, 1.1);

    cast.forEach(({ model, runner, shadow, planes, mixer, action, joints, offset, mirrored, duration }, i) => {
      // Reuse each model at the nearest occurrence of its zone. At the end of
      // the strip the voxel tail exits right while the faceted nose enters left.
      const lap = Math.round((progress - i - .5) / cast.length) * cast.length;
      const start = i + (follow ? lap : 0);
      const x = inspecting ? start + .5 : progress - (follow ? 0 : lap);
      runner.visible = shadow.visible = inspecting ? start >= left && start < left + zones :
        x > start - .5 && x < start + 1.55;
      if (!runner.visible) return;
      planes[0].constant = -start * width;
      planes[1].constant = (start + 1) * width;
      // The mixer skips unchanged values, so undo the last leap before it runs.
      joints.forEach(({ joint, rest }) => joint.quaternion.copy(rest));
      const other = mirrored !== swapped;
      if (inspecting) {
        action.stop();
      } else {
        action.play();
        const gait = gaits[i];
        const phase = 2 - gait.leap * (1 - arc) / 2 + (distance - reach * arc) / (gait.stride * Math.sin(yaw));
        mixer.setTime((phase + (other ? .5 : 0)) % 1 * duration);
      }
      joints.forEach(({ joint, poses, rest }) => {
        rest.copy(joint.quaternion);
        if (inspecting || !pose) return;
        const [pitch, trail] = poses[other ? 1 : 0];
        joint.rotation.set((pitch + trail * arc) * Math.PI / 180, 0, 0);
        joint.quaternion.slerp(rest, 1 - pose);
      });
      model.rotation.y = inspecting ? .55 : yaw;
      model.position.x = inspecting ? -.07 : -offset;
      runner.position.set(x * width, inspecting ? 0 : lift * hop, 0);
      runner.rotation.set(.075, 0, inspecting ? 0 : -.13 * Math.sin(Math.PI * arc / 2) * pose);
      const stretch = inspecting ? 1 : squash;
      runner.scale.set(stretch ** -.5, stretch, stretch ** -.5);
      const shade = inspecting ? 0 : hop;
      shadow.position.set(x * width, -.015, -2);
      shadow.scale.set(.46 - .16 * shade, .063 - .02 * shade, 1);
      shadow.material.opacity = .17 - .095 * shade;
    });
    renderer.render(scene, camera);
    return Math.floor(progress);
  }
  return { draw, resize, zoneAt };
}
