import React from 'react';
import { Composition, registerRoot } from 'remotion';
import { Commercial, type CommercialProps } from './Commercial';

const RemotionRoot: React.FC = () => (
  <Composition
    id="Commercial"
    component={Commercial}
    durationInFrames={300}
    fps={30}
    width={1080}
    height={1920}
    defaultProps={{} as CommercialProps}
    calculateMetadata={({ props }) => ({
      durationInFrames: props.durationInFrames || 300,
      fps: props.fps || 30,
      width: props.width || 1080,
      height: props.height || 1920,
    })}
  />
);

registerRoot(RemotionRoot);
