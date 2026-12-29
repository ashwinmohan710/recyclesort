import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { BIN_COLOURS, buildCell, READY } from "./arm";
import { Cycle, Item, Job, jointsAt, schedule } from "./schedule";

type Seen = Item & { box?: number[]; outline?: number[][]; confidence?: number };
type Belt = { width: number; height: number; items: Seen[]; found: number; sorted_right: number };
type Plans = { cycles: Cycle[]; bins: Record<string, [number, number]> };

const VIEW = 900; // belt pixels visible in the camera
const PICK = 170; // pick line, pixels from the left edge of the view
const LEAD = 6; // seconds before the first item reaches the pick line
const METRES = 0.45 / 360; // metres per belt pixel
const css = (bin: string) => `#${BIN_COLOURS[bin].toString(16).padStart(6, "0")}`;

export default function App() {
  const [data, setData] = useState<{ belt: Belt; plans: Plans; picture: HTMLImageElement } | null>(null);
  const [error, setError] = useState("");
  const [speed, setSpeed] = useState(55);
  const [playing, setPlaying] = useState(true);
  const [time, setTime] = useState(0);
  const feed = useRef<HTMLCanvasElement>(null);
  const host = useRef<HTMLDivElement>(null);
  const cell = useRef<ReturnType<typeof buildCell> | null>(null);
  const textures = useRef(new Map<number, THREE.Texture>());

  useEffect(() => {
    const read = async <T,>(name: string): Promise<T> => {
      const response = await fetch(`/api/recording/${name}`);
      if (!response.ok) throw new Error(`Could not load ${name}`);
      return response.json();
    };
    const picture = new Image();
    picture.src = "/api/recording/belt.jpg";
    Promise.all([read<Belt>("belt.json"), read<Plans>("cycles.json"), picture.decode()])
      .then(([belt, plans]) => setData({ belt, plans, picture }))
      .catch((e) => setError(e.message));
  }, []);

  const jobs = useMemo(() => (data ? schedule(data.belt.items, data.plans.cycles, speed, LEAD) : []), [data, speed]);
  const end = data ? LEAD + data.belt.width / speed + 6 : 0;

  useEffect(() => {
    if (!data || !host.current) return;
    cell.current = buildCell(host.current, data.plans.bins);
    return () => {
      cell.current?.dispose();
      cell.current = null;
    };
  }, [data]);

  useEffect(() => {
    if (!playing || !data) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const step = Math.min((now - last) / 1000, 0.1);
      last = now;
      setTime((t) => (t + step > end ? 0 : t + step));
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, data, end]);

  const active = jobs.find((j) => j.cycle && time >= j.start! && time < j.start! + j.cycle.seconds);
  const gone = (j: Job) => j.start !== undefined && time >= j.arrives;

  useEffect(() => {
    const canvas = feed.current;
    if (!canvas || !data) return;
    const g = canvas.getContext("2d")!;
    const travelled = (time - LEAD) * speed; // belt pixel now under the pick line
    const left = travelled - PICK;
    g.fillStyle = "#30323a";
    g.fillRect(0, 0, VIEW, data.belt.height);
    g.drawImage(data.picture, -left, 0);
    for (const job of jobs) {
      const item = job.item as Seen;
      const screen = item.x - left;
      if (screen < -200 || screen > VIEW + 200) continue;
      if (gone(job)) {
        // the arm has lifted it off the belt
        const [x, y, w, h] = item.box!;
        g.fillStyle = "#30323a";
        g.fillRect(x - left - 3, y - 3, w + 6, h + 6);
        continue;
      }
      if (!item.outline) continue;
      g.strokeStyle = css(item.guess!) === "#33363b" ? "#ffffff" : css(item.guess!);
      g.lineWidth = 3;
      g.beginPath();
      item.outline.forEach(([x, y], i) => (i ? g.lineTo(x - left, y) : g.moveTo(x - left, y)));
      g.closePath();
      g.stroke();
      const [x, y] = item.box!;
      const label = `${item.guess} ${Math.round(item.confidence! * 100)}%`;
      g.font = "700 17px Archivo, sans-serif";
      g.fillStyle = g.strokeStyle;
      g.fillRect(x - left, Math.max(y - 24, 0), g.measureText(label).width + 12, 22);
      g.fillStyle = "#111";
      g.fillText(label, x - left + 6, Math.max(y - 24, 0) + 17);
    }
    g.setLineDash([10, 8]);
    g.strokeStyle = "#ff4d2e";
    g.lineWidth = 3;
    g.beginPath();
    g.moveTo(PICK, 0);
    g.lineTo(PICK, data.belt.height);
    g.stroke();
    g.setLineDash([]);
  }, [data, jobs, time, speed]);

  useEffect(() => {
    const view = cell.current;
    if (!view || !data) return;
    const holding = active && time - active.start! >= active.cycle!.grip && time - active.start! < active.cycle!.release;
    view.pose(active ? jointsAt(active.cycle!, time - active.start!) : READY, Boolean(holding));
    // the next item on its way (or the one in the gripper) as a flat cut-out from the camera picture
    const carried = holding ? active : undefined;
    const waiting = jobs.find((j) => j.outcome !== "not seen" && time < j.arrives);
    const shown = carried ?? waiting;
    const box = (shown?.item as Seen | undefined)?.box;
    view.item.visible = Boolean(box);
    if (shown && box) {
      let texture = textures.current.get(shown.item.id);
      if (!texture) {
        texture = cutout(data.picture, box, (shown.item as Seen).outline!);
        textures.current.set(shown.item.id, texture);
      }
      (view.item.material as THREE.MeshBasicMaterial).map = texture;
      (view.item.material as THREE.MeshBasicMaterial).needsUpdate = true;
      view.item.scale.set(box[2] * METRES, box[3] * METRES, 1);
      view.item.rotation.z = Math.PI / 2;
      if (carried) view.item.position.copy(view.grip());
      else {
        const along = (shown.arrives - time) * speed * METRES;
        view.item.position.set(0.4 + (0.2 * shown.item.y) / data.belt.height, along, view.beltTop + 0.004);
        view.item.visible = along < 1.1;
      }
    }
    view.draw();
  });

  const done = jobs.filter((j) => time >= j.arrives);
  const tally = (outcome: Job["outcome"]) => done.filter((j) => j.outcome === outcome).length;
  const problems = done.filter((j) => j.outcome !== "picked").reverse();

  return (
    <>
      <header>
        <h1>RECYCLESORT</h1>
        <div className="tallies">
          <span className="good">
            <b>{tally("picked")}</b> sorted
          </span>
          <span className="bad">
            <b>{tally("wrong bin")}</b> wrong bin
          </span>
          <span className="bad">
            <b>{tally("arm busy") + tally("not seen")}</b> missed
          </span>
        </div>
        <label>
          Belt speed
          <input type="range" min={20} max={140} value={speed} onChange={(e) => { setSpeed(Number(e.target.value)); setTime(0); }} />
          <span>{(speed * METRES * 100).toFixed(1)} cm/s</span>
        </label>
        <button onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Run"}</button>
        <button onClick={() => setTime(0)}>Restart</button>
      </header>
      {error && <p className="error">{error}</p>}
      <main>
        <section className="camera">
          <h2>Belt camera</h2>
          <canvas ref={feed} width={VIEW} height={360} aria-label="Belt camera with outlines and labels" />
          <h2>Misses and mistakes</h2>
          <ul>
            {problems.map((j) => (
              <li key={j.item.id}>
                <b>Item {j.item.id + 1}</b>
                {j.outcome === "wrong bin" && (
                  <span>
                    went to <Tag bin={j.item.guess!} />, belongs in <Tag bin={j.item.truth} />
                  </span>
                )}
                {j.outcome === "arm busy" && (
                  <span>
                    <Tag bin={j.item.truth} /> passed while the arm was busy
                  </span>
                )}
                {j.outcome === "not seen" && (
                  <span>
                    <Tag bin={j.item.truth} /> was not detected
                  </span>
                )}
              </li>
            ))}
            {problems.length === 0 && <li className="quiet">None so far.</li>}
          </ul>
        </section>
        <section className="cell">
          <div ref={host} className="view" />
          <div className="bins">
            {Object.keys(BIN_COLOURS).map((bin) => (
              <span key={bin}>
                <Tag bin={bin} />
                {done.filter((j) => j.cycle && j.cycle.bin === bin && time >= j.start! + j.cycle.release).length}
              </span>
            ))}
          </div>
        </section>
      </main>
    </>
  );
}

function Tag({ bin }: { bin: string }) {
  return (
    <i className="tag" style={{ background: css(bin), color: bin === "plastic" ? "#111" : "#fff" }}>
      {bin}
    </i>
  );
}

function cutout(picture: HTMLImageElement, box: number[], outline: number[][]) {
  const [x, y, w, h] = box;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const g = canvas.getContext("2d")!;
  g.beginPath();
  outline.forEach(([px, py], i) => (i ? g.lineTo(px - x, py - y) : g.moveTo(px - x, py - y)));
  g.closePath();
  g.clip();
  g.drawImage(picture, -x, -y);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}
