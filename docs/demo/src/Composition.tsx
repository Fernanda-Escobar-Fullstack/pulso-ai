import React from "react";
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

const scenes = [
  { kicker: "01 / OVERVIEW", title: "Pulso", subtitle: "An AI-assisted workspace for small food businesses.", nodes: ["Business workspace", "Management tools", "AI assistant"] },
  { kicker: "02 / INPUT", title: "Ask in Spanish", subtitle: "A business owner can send text, an image, or audio.", nodes: ["User input", "Authenticated API", "Business context"] },
  { kicker: "03 / PROCESSING", title: "Ground the response", subtitle: "The backend supplies context and validates the model's proposed plan.", nodes: ["FastAPI", "Gemini", "Policy checks"] },
  { kicker: "04 / RESPONSE", title: "Answer in context", subtitle: "Example response: “Puedo calcularlo con el precio de venta y el costo de la receta.”", nodes: ["Validated plan", "Business data", "Chat response"] },
  { kicker: "05 / CONFIRMATION", title: "Review before saving", subtitle: "A proposed change is shown for review. The backend checks permissions before writing.", nodes: ["Action preview", "User confirms", "PostgreSQL"] },
  { kicker: "06 / RESULT", title: "A traceable workflow", subtitle: "Saved records support recipes, sales, expenses and financial analysis.", nodes: ["Stored records", "Cost & margin views", "Workspace history"] },
];

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1) } as const;

const Scene: React.FC<{index: number}> = ({index}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const scene = scenes[index];
  const local = frame - index * 7 * fps;
  const enter = interpolate(local, [0, 0.7 * fps], [0, 1], clamp);
  return <div style={{position:"absolute", inset:0, padding:"58px 72px", opacity:enter, transform:`translateY(${(1-enter)*18}px)`}}>
    <div style={{color:"#76e7ce", fontSize:17, fontWeight:700, letterSpacing:3}}>{scene.kicker}</div>
    <div style={{fontSize:66, fontWeight:750, letterSpacing:-3, marginTop:24, lineHeight:1.05}}>{scene.title}</div>
    <div style={{fontSize:25, color:"#b9cbd1", marginTop:14, maxWidth:1050, lineHeight:1.35}}>{scene.subtitle}</div>
    {index === 1 && <div style={{marginTop:24, fontSize:23, color:"#76e7ce"}}>“¿Cuál es el margen de mi hamburguesa?”</div>}
    <div style={{position:"absolute", left:72, right:72, bottom:118, display:"flex", alignItems:"center", gap:16}}>
      {scene.nodes.map((node,i) => {
        const p = interpolate(local - i * 8, [0, fps * 0.65], [0, 1], clamp);
        return <React.Fragment key={node}>
          {i > 0 && <div style={{fontSize:30, color:"#76e7ce"}}>→</div>}
          <div style={{flex:1, minHeight:94, borderRadius:17, border:"1px solid #37625f", background:"#153438", display:"flex", alignItems:"center", justifyContent:"center", fontSize:23, fontWeight:650, opacity:p, transform:`translateY(${(1-p)*14}px)`}}>{node}</div>
        </React.Fragment>;
      })}
    </div>
  </div>;
};

export const PulsoDemo: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const index = Math.min(scenes.length-1, Math.floor(frame/(7*fps)));
  return <div style={{position:"absolute", inset:0, overflow:"hidden", background:"radial-gradient(ellipse at 85% 0%, #194944 0%, #10252c 42%, #0b1721 85%)", color:"#f0f8f5", fontFamily:"Arial, Helvetica, sans-serif"}}>
    <Scene index={index}/>
    <div style={{position:"absolute", bottom:40, left:72, right:72, display:"flex", justifyContent:"space-between", color:"#a5bbc0", fontSize:15, letterSpacing:1.3}}>
      <span>PULSO  /  ILLUSTRATED WORKFLOW</span><span>PRODUCT WALKTHROUGH</span>
    </div>
    <div style={{position:"absolute", bottom:0, left:0, height:5, width:`${100*(frame+1)/durationInFrames}%`, background:"#76e7ce"}}/>
  </div>;
};
