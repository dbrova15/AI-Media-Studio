import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {CinematicStill} from './cinematic-still';
import {Scene} from './scene';

const formats = {
  landscape: [1920, 1080],
  portrait: [1080, 1920],
  square: [1080, 1080],
};

function MountedScene({scene}) {
  return scene.cinematic ? <CinematicStill scene={scene} /> : <Scene scene={scene} />;
}

function Root() {
  return Object.entries(formats).map(([id, [width, height]]) => (
    <Composition
      key={id} id={id} component={MountedScene} width={width} height={height}
      fps={24} durationInFrames={144}
      defaultProps={{scene: {frames: 144}, fps: 24, width, height}}
      calculateMetadata={({props}) => ({
        durationInFrames: props.scene.frames, fps: props.fps,
        width: props.width, height: props.height,
      })}
    />
  ));
}

registerRoot(Root);
