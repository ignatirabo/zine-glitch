precision highp float;
/** @resolution */
uniform vec2 res;
/** @time */
uniform float seconds;
/** @content */
uniform sampler2D letters;
/** @label Bloom field */
uniform sampler2D field;
/** @label Printed grain */
uniform sampler2D printMap;
/**
 * @label Ink intensity
 * @range 0, 1
 * @default 0.94
 */
uniform float intensity;
/**
 * @label Cycle in seconds
 * @range 3, 20
 * @default 8
 */
uniform float cycle;
float mask(vec2 p) {
 if (p.x < 0. || p.x > 1. || p.y < 0. || p.y > 1.) return 0.;
 return texture2D(letters,p).a;
}
float strip(float y,float pos,float size){
 return step(pos,y)-step(pos+size,y);
}
void main(){
 vec2 uv=gl_FragCoord.xy/res;
 vec2 q=vec2(uv.x,1.-uv.y);
 float phase=fract(seconds/cycle);
 float t=6.2831853*phase;
 float face=smoothstep(.35,.41,q.x);
 float a=strip(q.y,.397,.067);
 float b=strip(q.y,.498,.021);
 float c=strip(q.y,.67,.037);
 float cut=(a*(6.5+1.5*sin(t))-b*6.+c*3.)*face;
 float sep=(.65+face*(1.3+5.*a+3.*b+3.*c))*(.93+.14*cos(t));
 vec2 d=vec2(1./652.,0.);
 vec2 p=uv-d*cut;
 float k=mask(p);
 float cy=mask(p+d*sep);
 float mg=mask(p-d*sep);
 float alpha=max(k,max(cy,mg));
 vec3 cyan=vec3(0.,.84,.95);
 vec3 pink=vec3(1.,.045,.42);
 vec3 gold=vec3(1.,.85,.035);
 vec3 black=vec3(.042,.035,.06);
 vec2 pos=vec2(.074+.88*uv.x,.268+.476*uv.y);
 float f=texture2D(field,pos).g;
 vec3 raw=texture2D(printMap,pos).rgb;
 float grain=dot(raw,vec3(.299,.587,.114));
 float s=f*4.15+.16*uv.x+phase;
 float wave=fract(s+.04*(grain-.5));
 float comb=step(.48,fract(uv.x*306.));
 float grad=.5+.5*sin(6.2831853*(.8*uv.x+.18*uv.y+f*.35)+t);
 vec3 ink=mix(cyan,pink,smoothstep(.32,.63,grad));
 ink=mix(ink,gold,smoothstep(.81,.96,grad));
 float band=1.-smoothstep(.073,.12,abs(wave-.32));
 float echo=1.-smoothstep(.012,.025,abs(wave-.48));
 vec3 base=black+raw*.115;
 float density=(.51+.49*face)*(.72+.28*comb);
 vec3 tone=mix(base,ink,band*density*intensity);
 tone=mix(tone,mix(cyan,pink,1.-grad),echo*.86*intensity);
 vec3 fringe=mix(cyan,pink,step(cy,mg));
 vec3 col=mix(fringe,tone,k/max(alpha,.0001));
 gl_FragColor=vec4(col*alpha,alpha);
}