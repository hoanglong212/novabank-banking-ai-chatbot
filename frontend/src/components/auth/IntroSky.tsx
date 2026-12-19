import { memo } from 'react';

// A deterministic night sky keeps the stars fixed between story beats.
const stars = Array.from({ length: 225 }, (_, i) => ({
  x: (i * 617.83 + 39) % 1440,
  y: (i * i * 11.617 + i * 17.72 + 33) % 900,
  radius: .42 + (i % 8) * .115,
}));

function Silk({ reverse }: { reverse: boolean }) {
  const id = reverse ? 'nova-blue' : 'nova-lilac';
  const colors = reverse
    ? ['#4360ee', '#98cfff', '#cbc3ff', '#7456ff', '#9d4dff']
    : ['#8840fb', '#ffc3fd', '#bf87ff', '#7953ff', '#7d5bff'];
  // Section curves spread at the crests, then cross at the folds.
  const curve = (t: number) =>
    `M-40 ${46 + 220*t} C280 ${-80 + 540*t} 380 ${560 - 380*t} 786 ${326 + 68*t} S1250 ${38 + 370*t} 1510 ${163 - 92*t}`;
  return <svg viewBox="0 0 1440 570" preserveAspectRatio="none" className={'intro-silk ' + id}>
    <defs>
      <linearGradient id={id}>
        {colors.map((color, i) => <stop key={i} offset={i/4} stopColor={color} />)}
      </linearGradient>
    </defs>
    <g fill="none" stroke={'url(#' + id + ')'}>
      {Array.from({length: 94}, (_, i) => {
        const t = i / 93;
        const shine = Math.exp(-Math.pow((t-.25)*13, 2));
        return <path key={i} d={curve(t)} strokeWidth={i % 13 === 0 ? 1.6 : .85} opacity={.055 + shine*.31 + (1-t)*.09} />;
      })}
      <path d={curve(.25)} strokeWidth="18" opacity=".38" className="intro-haze" />
      <path d={curve(.25)} strokeWidth="1.6" opacity=".9" />
    </g>
  </svg>;
}

export const IntroSky = memo(function IntroSky() {
  return <div className="intro-sky" aria-hidden="true">
    <svg className="intro-stars" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
      {stars.map(({x,y,radius}, i) => <circle key={i} cx={x} cy={y} r={radius} opacity={.18 + i%7*.092} />)}
      {[[230,229],[128,476],[1120,201],[1298,558],[452,103],[980,710],[665,174],[787,664]].map(([x,y]) =>
        <path key={x} transform={`translate(${x},${y})`} d="M0 -7 Q.6 -.6 6 0 Q.6 .6 0 7 Q-.6 .6 -6 0 Q-.6 -.6 0 -7" />)}
    </svg>
    <div className="intro-meteors">
      {[0,1,2,3,4].map(i => <i key={i} />)}
    </div>
    <Silk reverse={false} /><Silk reverse />
  </div>;
});
