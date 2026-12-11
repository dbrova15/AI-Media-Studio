import React from 'react';
import {
  AbsoluteFill, Easing, Img, OffthreadVideo, interpolate, staticFile,
  useCurrentFrame, useVideoConfig,
} from 'remotion';
import {Effects} from './effects';

function MediaLayer({layer, camera, progress, depth, foreground}) {
  const from = camera.from ?? [1.06, 0, 0];
  const to = camera.to ?? [1.18, -2, 1];
  const [zoom, x, y] = from.map((value, index) => value + (to[index] - value) * progress * depth);
  const style = {
    height: '100%', width: '100%', objectFit: layer.fit ?? 'cover',
    transform: `translate(${x}%, ${y}%) scale(${zoom})`,
    opacity: layer.opacity ?? 1,
    ...(foreground ? {filter: 'drop-shadow(0 16px 36px #000a)'} : {}),
  };
  const src = staticFile(layer.source);
  return layer.kind === 'video'
    ? <OffthreadVideo src={src} style={style} muted trimBefore={layer.trim_frames ?? 0} />
    : <Img src={src} style={style} />;
}

function Labels({scene, accent}) {
  const frame = useCurrentFrame();
  const {fps, width, height} = useVideoConfig();
  const portrait = width < height;
  const unit = Math.min(width, height) / 1080;
  const enter = interpolate(frame, [0, fps * .7], [0, 1], {
    extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic),
  });
  const cue = (scene.captions ?? []).find((item) => frame * 1000 / fps >= item.start_ms &&
                                                   frame * 1000 / fps < item.end_ms);
  return <>
    <div style={{
      position: 'absolute', top: '8%', left: '7%', right: '6%', opacity: enter,
      transform: `translateY(${(1 - enter) * 24 * unit}px)`,
    }}>
      {scene.kicker && <div style={{
        color: accent, fontSize: 25 * unit, letterSpacing: '.19em', fontWeight: 700,
        display: 'flex', gap: 18 * unit, alignItems: 'center',
      }}>
        <span style={{width: 43 * unit, height: 2 * unit, background: accent}} />
        {scene.kicker}
      </div>}
      {scene.title && <div style={{
        fontSize: (portrait ? 71 : 86) * unit, fontWeight: 780,
        letterSpacing: '-.045em', lineHeight: 1, marginTop: 13 * unit,
        textShadow: '0 3px 24px #001219cc',
      }}>{scene.title}</div>}
    </div>
    {cue && <div style={{
      position: 'absolute', bottom: portrait ? '13%' : '8%', left: '8%', right: '8%',
      fontSize: (portrait ? 47 : 45) * unit, textAlign: 'center', lineHeight: 1.3,
    }}><span style={{
      background: '#06151dec', borderBottom: `2px solid ${accent}`,
      padding: `${8 * unit}px ${21 * unit}px`, borderRadius: 5,
      boxDecorationBreak: 'clone', WebkitBoxDecorationBreak: 'clone',
    }}>{cue.text}</span></div>}
  </>;
}

export function Scene({scene}) {
  const frame = useCurrentFrame();
  const {width, height} = useVideoConfig();
  const progress = interpolate(frame, [0, Math.max(1, scene.frames - 1)], [0, 1],
                               {easing: Easing.inOut(Easing.sin)});
  const accent = scene.accent ?? '#b2eadc';
  const camera = scene.camera ?? {};
  const showcase = scene.layout === 'showcase' && scene.kind !== 'video';
  const wide = width > height;
  return <AbsoluteFill style={{background: '#091620', color: '#f5f4e9',
                               fontFamily: '"Segoe UI", sans-serif', overflow: 'hidden'}}>
    {showcase && <AbsoluteFill style={{filter: 'blur(64px) brightness(.36)', transform: 'scale(1.2)'}}>
      <MediaLayer layer={scene} camera={camera} progress={progress} depth={1} />
    </AbsoluteFill>}
    {scene.source && <AbsoluteFill style={showcase ? {
      left: wide ? '37%' : '10%', width: wide ? '56%' : '80%',
      top: wide ? '7%' : '22%', height: wide ? '81%' : '66%',
    } : {}}>
      <MediaLayer layer={showcase ? {...scene, fit: 'contain'} : scene}
                  camera={camera} progress={progress} depth={1} foreground={showcase} />
    </AbsoluteFill>}
    {(scene.layers ?? []).map((layer, index) => <AbsoluteFill key={index}>
      <MediaLayer layer={layer} camera={camera} progress={progress}
                  depth={layer.depth ?? 1.45} foreground />
    </AbsoluteFill>)}
    <Effects effects={scene.effects ?? []} accent={accent} />
    <AbsoluteFill style={{
      background: 'linear-gradient(180deg,#051018b8,transparent 40%,transparent 68%,#050e17aa)',
    }} />
    <Labels scene={scene} accent={accent} />
  </AbsoluteFill>;
}
