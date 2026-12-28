import React from "react";
import { Composition } from "remotion";
import { PulsoDemo } from "./Composition";
export const RemotionRoot: React.FC = () => (
  <Composition id="PulsoDemo" component={PulsoDemo} durationInFrames={42*24} fps={24} width={1280} height={720}/>
);
