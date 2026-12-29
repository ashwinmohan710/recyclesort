/** The 3D cell: the Panda arm from its URDF, the belt, five bins and the item in the gripper. */
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import URDFLoader, { URDFRobot } from "urdf-loader";

export const BIN_COLOURS: Record<string, number> = { plastic: 0xf2b705, metal: 0x8d99a6, paper: 0x1f6fd1, glass: 0x1f9d5b, other: 0x33363b };
export const READY = [0, -0.785, 0, -2.356, 0, 1.571, 0.785];
const BELT_TOP = 0.09;

export function buildCell(host: HTMLElement, bins: Record<string, [number, number]>) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xe4e7e9);
  const camera = new THREE.PerspectiveCamera(42, 1, 0.05, 20);
  camera.up.set(0, 0, 1);
  camera.position.set(1.55, -0.9, 1.15);
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  renderer.shadowMap.enabled = true;
  host.appendChild(renderer.domElement);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.1, 0, 0.25);
  controls.maxPolarAngle = Math.PI / 2 - 0.05;
  controls.update();

  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f96, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 1.6);
  sun.position.set(1.5, -1, 2.5);
  sun.castShadow = true;
  scene.add(sun);

  const solid = (w: number, d: number, h: number, colour: number, x: number, y: number, z: number) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(w, d, h), new THREE.MeshStandardMaterial({ color: colour }));
    mesh.position.set(x, y, z);
    mesh.receiveShadow = true;
    mesh.castShadow = true;
    scene.add(mesh);
    return mesh;
  };
  const floor = solid(4, 4, 0.02, 0xc9ced3, 0, 0, -0.03);
  floor.castShadow = false;
  solid(0.3, 2.2, BELT_TOP, 0x34353a, 0.5, 0, BELT_TOP / 2);
  for (const side of [0.34, 0.66]) solid(0.02, 2.2, BELT_TOP + 0.02, 0xf2b705, side, 0, BELT_TOP / 2);
  const tray = (name: string, [x, y]: [number, number]) => {
    const colour = BIN_COLOURS[name];
    solid(0.2, 0.2, 0.015, colour, x, y, 0.008);
    for (const [dx, dy, w, d] of [[0.1, 0, 0.012, 0.21], [-0.1, 0, 0.012, 0.21], [0, 0.1, 0.21, 0.012], [0, -0.1, 0.21, 0.012]]) {
      solid(w, d, 0.14, colour, x + dx, y + dy, 0.07);
    }
  };
  Object.entries(bins).forEach(([name, at]) => tray(name, at));

  let robot: URDFRobot | null = null;
  const loader = new URDFLoader();
  loader.loadMeshCb = (url, manager, done) => {
    new STLLoader(manager).load(url, (geometry) => {
      geometry.computeVertexNormals();
      const dark = /hand|finger/.test(url);
      const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({ color: dark ? 0x3a3d42 : 0xfafafa, roughness: 0.45 }));
      mesh.castShadow = true;
      done(mesh);
      draw();
    });
  };
  loader.load("panda/panda.urdf", (loaded) => {
    robot = loaded;
    scene.add(robot);
    pose(READY, false);
  });

  const item = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ transparent: true, side: THREE.DoubleSide }));
  item.visible = false;
  scene.add(item);

  function pose(joints: number[], closed: boolean) {
    if (!robot) return;
    joints.forEach((q, i) => robot!.setJointValue(`panda_joint${i + 1}`, q));
    robot.setJointValue("panda_finger_joint1", closed ? 0.015 : 0.04);
    robot.setJointValue("panda_finger_joint2", closed ? 0.015 : 0.04);
  }

  /** Where the gripper is holding something right now. */
  function grip(): THREE.Vector3 {
    const hand = robot?.links["panda_hand"];
    scene.updateMatrixWorld(true);
    return hand ? hand.localToWorld(new THREE.Vector3(0, 0, 0.1)) : new THREE.Vector3();
  }

  function draw() {
    const { clientWidth: width, clientHeight: height } = host;
    if (renderer.domElement.clientWidth !== width || renderer.domElement.clientHeight !== height) {
      renderer.setSize(width, height);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    }
    renderer.render(scene, camera);
  }
  controls.addEventListener("change", draw);

  return {
    pose,
    grip,
    draw,
    item,
    beltTop: BELT_TOP,
    dispose() {
      controls.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    },
  };
}
