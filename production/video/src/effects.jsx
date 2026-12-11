import React from 'react';
import {AbsoluteFill, random, useCurrentFrame} from 'remotion';

export function Effects({effects, accent}) {
  const frame = useCurrentFrame();
  return <>
    {effects.includes('glow') && <AbsoluteFill style={{
      background: `radial-gradient(ellipse at 73% 41%, ${accent}40, transparent 62%)`,
      mixBlendMode: 'screen',
    }} />}
    {effects.includes('mist') && <AbsoluteFill style={{
      background: 'radial-gradient(ellipse at 62% 111%, #a5dfe451, transparent 58%)',
      transform: `translateX(${Math.sin(frame / 40) * 9}%)`,
    }} />}
    {effects.includes('particles') && Array.from({length: 22}, (_, i) => {
      const depth = random(`depth-${i}`);
      return <div key={i} style={{
        position: 'absolute', left: `${(random(`x-${i}`) * 100 + frame * depth * .07) % 100}%`,
        top: `${(random(`y-${i}`) * 100 - frame * depth * .05 + 100) % 100}%`,
        width: 2 + depth * 3, height: 2 + depth * 3, borderRadius: '50%',
        background: accent, opacity: .15 + .5 * depth, boxShadow: `0 0 10px ${accent}`,
      }} />;
    })}
  </>;
}
