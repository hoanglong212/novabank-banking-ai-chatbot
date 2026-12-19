// One ribbon, repeated by quarter turns, leaves a four-point nova in the centre.
// Keep the launch animation, the masthead and the favicon on the same contours.
import { mkdirSync, writeFileSync } from 'node:fs';
import { svgContours } from './source-paths.mjs';

const output = new URL('../public/animations/nova-intro-vector/', import.meta.url);
const turns = [0, 90, 180, 270];
const ribbon = [
  {
    id: 'silk',
    d: 'M 0 -98 C 10 -100 22 -90 28 -79 C 41 -54 59 -32 86 -20 C 56 -7 12 -8 -7 -37 C -17 -52 -17 -78 -7 -92 C -5 -95 -3 -97 0 -98 Z',
    from: [-10, -97], to: [79, -20],
    stops: [[0,'#f3ddff'],[.25,'#cca9ff'],[.6,'#8750ff'],[1,'#491cc9']],
  },
  {
    id: 'fold',
    d: 'M 0 -98 C 10 -100 22 -90 28 -79 C 41 -54 59 -32 86 -20 C 26 -28 29 -69 0 -98 Z',
    from: [1, -96], to: [79, -20],
    stops: [[0,'#6932e0'],[.45,'#ab8cff'],[.86,'#f5edff'],[1,'#ffffff']],
  },
];

function staticLogo() {
  const gradients = ribbon.map(({id, from, to, stops}) =>
    `    <linearGradient id="${id}" gradientUnits="userSpaceOnUse" x1="${from[0]}" y1="${from[1]}" x2="${to[0]}" y2="${to[1]}">
${stops.map(([offset, color]) => `      <stop offset="${offset}" stop-color="${color}"/>`).join('\n')}
    </linearGradient>`).join('\n');
  const paths = ribbon.map(({id, d}) => `      <path fill="url(#${id})" d="${d}"/>`).join('\n');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="-102 -102 204 204" role="img" aria-label="NovaBank">
  <defs>
${gradients}
    <g id="ribbon">
${paths}
    </g>
  </defs>
${turns.map(turn => `  <use href="#ribbon" transform="rotate(${turn})"/>`).join('\n')}
</svg>
`;
}

const duration = 69;
const centre = [640, 304, 0];
const layers = [];
const fixed = k => ({ a: 0, k });
const rgb = hex => [1,3,5].map(i => +(parseInt(hex.slice(i, i + 2), 16) / 255).toFixed(4));
const size = n => [n, n, 100];
const keys = points => ({
  a: 1, k: points.map(([t, value], index) => ({
    t, s: Array.isArray(value) ? value : [value],
    ...(index < points.length - 1 ? { o: { x: .2, y: 0 }, i: { x: .37, y: 1 } } : {}),
  })),
});
const group = (...items) => ({ ty: 'gr', it: [...items, {
  ty: 'tr', p: fixed([0,0]), a: fixed([0,0]), s: fixed([100,100]), r: fixed(0), o: fixed(100),
}] });
function layer(name, shapes, motion) {
  layers.push({
    ddd: 0, ind: layers.length + 1, ty: 4, nm: name, sr: 1, ip: 0, op: duration, st: 0, bm: 0, ao: 0,
    ks: { p: fixed(centre), a: fixed([0,0,0]), s: fixed(size(100)), r: fixed(0), o: fixed(100), ...motion }, shapes,
  });
}
const shape = d => ({ ty: 'sh', ks: fixed(svgContours(d)[0]) });
const fill = (color, opacity) => ({ ty: 'fl', c: fixed([...rgb(color), 1]), o: fixed(opacity), r: 1 });
function face({ d, from, to, stops }) {
  // The moving highlight comes to rest on the exact static gradient.
  const sweep = ([x, y]) => keys([[0,[x-30,y-20]], [19,[x-12,y-15]], [36,[x+18,y+9]], [54,[x,y]]]);
  return group(shape(d), {
    ty: 'gf', t: 1, r: 1, o: fixed(100), s: sweep(from), e: sweep(to),
    g: { p: stops.length, k: fixed(stops.flatMap(([offset, color]) => [offset, ...rgb(color)])) },
  });
}

// A narrow crescent circles the mark. Its leading point glints as it
// reaches the top fold, then recedes so only the brand remains.
const glint = 'M 0 -13 C 1 -3 3 -1 13 0 C 3 1 1 3 0 13 C -1 3 -3 1 -13 0 C -3 -1 -1 -3 0 -13 Z';
const arc = 'M 0 -146.5 C -81 -146.5 -145 -80 -145 0 C -145 -79 -79 -143.5 0 -143.5 Z';
const orbit = {
  r: keys([[3,-240],[43,0]]),
  s: keys([[3,size(138)],[26,size(100)],[43,size(68)]]),
  o: keys([[3,0],[10,100],[34,100],[43,0]]),
};
function halo(x,y) {
  // Radial gradient with a bright core and a long transparent falloff.
  return group(
    { ty:'el', d:1, p:fixed([x,y]), s:fixed([68,68]) },
    { ty:'gf', t:2, r:1, o:fixed(100), s:fixed([x,y]), e:fixed([x+34,y]), h:fixed(0), a:fixed(0),
      g:{p:2, k:fixed([0,...rgb('#f8ddff'),1,...rgb('#9857ff'), 0,.9,.15,.5,.44,.16,1,0])} },
  );
}
layer('Orbiting light', [
  group({ty:'el', d:1, p:fixed([0,-145]), s:fixed([5,5])}, fill('#ffffff',100)),
  group(shape(arc), fill('#eee0ff',85)), halo(0,-145),
], orbit);
layer('Glint', [group(shape(glint),fill('#ffffff',100)), halo(0,0)], {
  p: fixed([640,206,0]),
  o: keys([[35,0],[43,100],[53,0]]),
  s: keys([[35,size(10)],[43,size(118)],[53,size(0)]]),
});

for (const turn of turns) {
  // Move the local pivot radially while the four pieces rotate in unison.
  layer('Nova ribbon ' + turn, [...ribbon].reverse().map(face), {
    a: keys([[0,[-51,113,0]],[20,[-2,4,0]],[30,[0,0,0]]]),
    r: keys([[0,turn-98],[18,turn-7],[32,turn]]),
    s: keys([[0,size(58)],[18,size(102)],[30,size(100)]]),
    o: keys([[0,0],[7,100],[63,100],[69,0]]),
  });
}

const data = {v:'5.13.0',fr:30,ip:0,op:duration,w:1280,h:720,nm:'NovaBank | Nova',ddd:0,assets:[],layers};
mkdirSync(output, {recursive:true});
writeFileSync(new URL('animation.json', output), JSON.stringify(data));
writeFileSync(new URL('../public/novabank.svg', import.meta.url), staticLogo());
