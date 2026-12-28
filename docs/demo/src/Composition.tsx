import React from "react";
import { Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

const scenes = [
  { image: "dashboard", title: "Business overview", text: "The dashboard summarizes recorded income, costs and expenses for the selected period." },
  { image: "ingredients", title: "Ingredient prices", text: "Each ingredient has a base unit and a current reference price." },
  { image: "products", title: "Product catalog", text: "Compare production costs, selling prices and gross profit across products." },
  { image: "recipe", title: "Recipe breakdown", text: "Open a product to inspect ingredient quantities, costs and the calculated margin." },
  { image: "purchases", title: "Purchase records", text: "Review dated purchases and the unit prices recorded for each ingredient." },
  { image: "sales", title: "Sales history", text: "Recorded sales preserve the quantities, prices and costs used at the time." },
  { image: "analysis", title: "Financial analysis", text: "Explore period results and break-even calculations using recorded business data." },
  { image: "chat-live", title: "A live AI answer", text: "The user asks which products have the highest gross margin. Gemini responds using the demo business context." },
  { image: "confirmation", title: "Review an action", text: "The assistant proposes a sale. The user can inspect the details, confirm or cancel before saving." },
  { image: "settings", title: "Assistant settings", text: "Manage business instructions and inspect the assistant configuration from the workspace." },
];

export const PulsoDemo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const index = Math.min(scenes.length - 1, Math.floor(frame / (6 * fps)));
  const scene = scenes[index];
  const local = frame - index * 6 * fps;
  const fade = interpolate(local, [0, 0.45 * fps], [0, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.16, 1, 0.3, 1),
  });
  const zoom = interpolate(local, [0, 6 * fps], [1, 1.018], { extrapolateRight: "clamp" });
  return <div style={{position:"absolute", inset:0, background:"#10151c", color:"#f7f8fa", fontFamily:"Arial, Helvetica, sans-serif"}}>
    <div style={{position:"absolute", left:34, right:34, top:27, display:"flex", alignItems:"center", justifyContent:"space-between"}}>
      <div style={{fontSize:29, fontWeight:800, letterSpacing:-1}}>Pulso <span style={{color:"#ff4256"}}>AI</span></div>
      <div style={{fontSize:14, letterSpacing:2, color:"#a9b5c2"}}>PRODUCT WALKTHROUGH</div>
    </div>
    <div style={{position:"absolute", left:32, top:125, width:928, height:522, borderRadius:14, overflow:"hidden", border:"1px solid #404956", background:"#fff", opacity:fade}}>
      <Img src={staticFile('screenshots/'+scene.image+'.jpg')} style={{width:"100%", height:"100%", objectFit:"contain", transform:`scale(${zoom})`}}/>
    </div>
    <div style={{position:"absolute", left:986, top:155, width:265, opacity:fade}}>
      <div style={{fontSize:16, color:"#ff6574", fontWeight:700, letterSpacing:2}}>{String(index+1).padStart(2,"0")} / {scenes.length}</div>
      <div style={{fontSize:37, fontWeight:750, lineHeight:1.08, letterSpacing:-1.5, marginTop:21}}>{scene.title}</div>
      <div style={{fontSize:22, lineHeight:1.42, color:"#bcc7d1", marginTop:20}}>{scene.text}</div>
    </div>
    <div style={{position:"absolute", left:34, bottom:23, fontSize:14, color:"#a9b5c2", letterSpacing:1}}>REAL INTERFACE · DEMO BUSINESS DATA</div>
    <div style={{position:"absolute", bottom:0, left:0, height:4, width:`${100*(frame+1)/durationInFrames}%`, background:"#ff4256"}}/>
  </div>;
};
