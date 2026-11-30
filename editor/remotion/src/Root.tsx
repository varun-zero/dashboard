import { Composition } from "remotion";
import { ShortMaster, calculateMetadata } from "./compositions/ShortMaster";
import { defaultProps } from "./types";
import { VIDEO_FPS, VIDEO_HEIGHT, VIDEO_WIDTH } from "./constants";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="ShortMaster"
      component={ShortMaster}
      calculateMetadata={calculateMetadata}
      defaultProps={defaultProps}
      durationInFrames={120}
      fps={VIDEO_FPS}
      width={VIDEO_WIDTH}
      height={VIDEO_HEIGHT}
    />
  );
};
