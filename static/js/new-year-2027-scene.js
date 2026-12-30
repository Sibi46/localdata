import * as THREE from '../vendor/three-r180/three.module.min.js';
import {FontLoader} from '../vendor/three-r180/FontLoader.js';
import {TextGeometry} from '../vendor/three-r180/TextGeometry.js';

const TAU=Math.PI*2;
const ease=t=>{t=THREE.MathUtils.clamp(t,0,1);return t*t*(3-2*t);};

/** A self-contained 12-second campaign, not a carousel of flat images. */
export class NewYear2027Hero {
  static async create(root){
    const hero=new NewYear2027Hero(root);
    try{await hero.build();hero.connect();return hero;}
    catch(error){hero.renderer.dispose();throw error;}
  }

  constructor(root){
    this.root=root;this.host=root.querySelector('[data-ny27-viewport]');
    this.motion=matchMedia('(prefers-reduced-motion: reduce)');
    this.renderer=new THREE.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'});
    this.renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.5));
    this.renderer.setClearColor(0x000000,0);this.renderer.outputColorSpace=THREE.SRGBColorSpace;
    this.renderer.toneMapping=THREE.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.15;
    this.renderer.setSize(1,1,false);this.renderer.domElement.setAttribute('aria-hidden','true');
    this.camera=new THREE.PerspectiveCamera(38,1,.1,50);this.camera.position.set(0,.12,8.4);
    this.scene=new THREE.Scene();this.frame=0;this.last=0;this.elapsed=0;this.visible=false;this.paused=false;
    this.scene.add(new THREE.HemisphereLight(0xc9eaff,0x071b51,2));
    this.key=new THREE.DirectionalLight(0xe2f7ff,4);this.key.position.set(-3,4,5);this.scene.add(this.key);
    this.rim=new THREE.DirectionalLight(0x167bff,5);this.rim.position.set(4,1,-2);this.scene.add(this.rim);
  }

  mesh(geometry,material,parent=this.scene){const mesh=new THREE.Mesh(geometry,material);parent.add(mesh);return mesh;}
  metal(color=0x67baff,roughness=.15){return new THREE.MeshStandardMaterial({color,metalness:.88,roughness,envMapIntensity:1.6});}

  texture(draw,size=128){const canvas=document.createElement('canvas');canvas.width=canvas.height=size;draw(canvas.getContext('2d'),size);const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;return texture;}

  glow(color=0x62baff,size=3){
    const material=new THREE.SpriteMaterial({map:this.glowTexture,color,transparent:true,opacity:.5,depthWrite:false,blending:THREE.AdditiveBlending});
    const sprite=new THREE.Sprite(material);sprite.scale.set(size,size,1);return sprite;
  }

  async build(){
    this.glowTexture=this.texture((ctx,s)=>{const g=ctx.createRadialGradient(s/2,s/2,0,s/2,s/2,s/2);g.addColorStop(0,'#fff');g.addColorStop(.12,'#fff9');g.addColorStop(.45,'#fff2');g.addColorStop(1,'#fff0');ctx.fillStyle=g;ctx.fillRect(0,0,s,s);});
    const environment=this.texture((ctx,s)=>{
      ctx.fillStyle='#07172f';ctx.fillRect(0,0,s,s);
      for(const [x,y,w,h,color] of [[8,10,34,100,'#edfaff'],[75,18,24,72,'#c7edff'],[20,113,70,4,'#d6f4ff'],[103,0,5,128,'#73a9ff']]){ctx.fillStyle=color;ctx.fillRect(x,y,w,h);}
    });
    environment.mapping=THREE.EquirectangularReflectionMapping;
    const pmrem=new THREE.PMREMGenerator(this.renderer);this.environment=pmrem.fromEquirectangular(environment);this.scene.environment=this.environment.texture;pmrem.dispose();environment.dispose();
    this.groups={};for(const name of ['ball','glasses','city','year']){const group=new THREE.Group();group.visible=false;this.scene.add(group);this.groups[name]=group;}
    this.buildBall();this.buildGlasses();this.buildCity();await this.buildYear();this.buildParticles();
    this.halo=this.glow(0x287fff,7);this.halo.position.set(0,-.8,-3);this.scene.add(this.halo);
    this.host.append(this.renderer.domElement);this.root.classList.add('is-webgl');this.root.dataset.ny27Renderer='webgl';
  }

  buildBall(){
    const group=this.groups.ball;this.ball=new THREE.Group();group.add(this.ball);
    this.mesh(new THREE.SphereGeometry(.98,24,16),this.metal(0x68c7ff,.1),this.ball);
    const tileGeo=new THREE.PlaneGeometry(.205,.205),materials=[0x5ba6dd,0xc4edff,0x2583cc,0x83d5ff,0xe6f6ff].map(c=>this.metal(c,.12));
    // Mirror facets are individually oriented in 3D; rotation changes reflections.
    for(let row=1;row<13;row++){
      const latitude=row/14*Math.PI,r=Math.sin(latitude),y=Math.cos(latitude);
      for(let col=0;col<26;col++){
        const longitude=col/26*TAU,tile=this.mesh(tileGeo,materials[(row*7+col*3)%materials.length],this.ball);
        tile.position.set(r*Math.cos(longitude),y,r*Math.sin(longitude));tile.lookAt(tile.position.clone().multiplyScalar(2));
        tile.scale.x=Math.max(.4,r);tile.scale.multiplyScalar(.94);
      }
    }
    const pin=this.mesh(new THREE.CylinderGeometry(.025,.025,.4,8),this.metal(),group);pin.position.y=1.25;
    this.ballGlow=this.glow(0x2a9dff,3.8);this.ballGlow.position.z=-1;group.add(this.ballGlow);
    this.beams=[];
    for(let n=0;n<4;n++){
      const beam=this.mesh(new THREE.PlaneGeometry(4,.65),new THREE.MeshBasicMaterial({map:this.glowTexture,color:0xc9edff,transparent:true,opacity:.3,depthWrite:false,blending:THREE.AdditiveBlending}),group);
      beam.position.z=-.7;beam.rotation.z=n*Math.PI/4;this.beams.push(beam);
    }
  }

  buildGlasses(){
    const group=this.groups.glasses;
    const glass=new THREE.MeshPhysicalMaterial({color:0x91d5ff,metalness:0,roughness:.07,transmission:.92,thickness:.12,ior:1.46,transparent:true,opacity:1,envMapIntensity:2.2,side:THREE.DoubleSide});
    const line=new THREE.MeshBasicMaterial({color:0xb2eaff,transparent:true,opacity:.66});
    const profile=[[.03,-.15],[.15,-.12],[.35,-.04],[.48,.13],[.51,.42],[.47,.73],[.41,.96]].map(([x,y])=>new THREE.Vector2(x,y));
    const geometry=new THREE.LatheGeometry(profile,28);
    this.glasses=[];
    for(const side of [-1,1]){
      const pivot=new THREE.Group();group.add(pivot);
      this.mesh(geometry,glass,pivot);
      const stem=this.mesh(new THREE.CylinderGeometry(.026,.035,.82,12),glass,pivot);stem.position.y=-.55;
      const base=this.mesh(new THREE.CylinderGeometry(.32,.35,.035,28),glass,pivot);base.position.y=-.98;
      const lip=this.mesh(new THREE.TorusGeometry(.41,.012,6,36),line,pivot);lip.rotation.x=Math.PI/2;lip.position.y=.96;
      const liquid=this.mesh(new THREE.CylinderGeometry(.47,.34,.3,28),new THREE.MeshPhysicalMaterial({color:0x65c5ff,roughness:.12,transmission:.55,thickness:.12,transparent:true,opacity:.62}),pivot);liquid.position.y=.12;
      this.glasses.push({pivot,side});
    }
    this.starburst=new THREE.Group();group.add(this.starburst);this.starburst.position.set(0,.77,.6);
    const starMat=new THREE.MeshBasicMaterial({color:0xecfbff,transparent:true,opacity:.95,depthWrite:false,blending:THREE.AdditiveBlending});
    for(let n=0;n<8;n++){const ray=this.mesh(new THREE.PlaneGeometry(n%2?.025:.045,n%2?.75:1.3),starMat,this.starburst);ray.rotation.z=n*Math.PI/8;}
    const flash=this.glow(0xc0ebff,2.7);this.starburst.add(flash);
  }

  buildCity(){
    const group=this.groups.city;this.cityBuildings=new THREE.Group();group.add(this.cityBuildings);
    const windowTexture=this.texture((ctx,s)=>{ctx.fillStyle='#0b2e60';ctx.fillRect(0,0,s,s);for(let y=4;y<s;y+=12)for(let x=4;x<s;x+=12){ctx.fillStyle=(x+y)%24?'#79bfff':'#164f8d';ctx.fillRect(x,y,3,6);}});
    const mat=new THREE.MeshStandardMaterial({color:0x4fa7ef,metalness:.55,roughness:.25,map:windowTexture,emissiveMap:windowTexture,emissive:0x367ac5,emissiveIntensity:.7});
    const box=new THREE.BoxGeometry(1,1,1);
    for(let n=0;n<27;n++){
      const x=(n-13)*.21,height=.23+((n*17)%11)/13+(1-Math.min(Math.abs(x)/3,1))*.65;
      const building=this.mesh(box,mat,this.cityBuildings);building.scale.set(.12+(n%3)*.04,height,.25+(n%4)*.05);building.position.set(x,-.92+height/2,(n%3)*-.22);
      if(n%5===0){const needle=this.mesh(new THREE.CylinderGeometry(.006,.014,.3,5),this.metal(),this.cityBuildings);needle.position.set(x,-.92+height+.15,building.position.z);}
    }
    const curve=new THREE.EllipseCurve(0,-1.05,3.2,2.2,0,Math.PI,false,0);
    const arc=new THREE.CatmullRomCurve3(curve.getPoints(64).map(p=>new THREE.Vector3(p.x,p.y,-.9)));
    this.mesh(new THREE.TubeGeometry(arc,64,.028,5,false),new THREE.MeshBasicMaterial({color:0x8bcbff}),group);
    const wide=this.mesh(new THREE.TubeGeometry(arc,64,.065,5,false),new THREE.MeshBasicMaterial({color:0x238cff,transparent:true,opacity:.16,depthWrite:false,blending:THREE.AdditiveBlending}),group);wide.position.z=-.01;
    const tickMaterial=new THREE.MeshBasicMaterial({color:0x79aade});
    for(let n=0;n<9;n++){const angle=n/8*Math.PI,tick=this.mesh(new THREE.BoxGeometry(.02,.1,.02),tickMaterial,group);tick.position.set(Math.cos(angle)*2.98,-1.05+Math.sin(angle)*2.03,-.88);tick.rotation.z=angle-Math.PI/2;}
    this.clockHand=this.mesh(new THREE.BoxGeometry(.018,1.2,.02),new THREE.MeshBasicMaterial({color:0xe0f4ff}),group);this.clockHand.geometry.translate(0,.6,0);this.clockHand.position.set(0,-1.05,-.75);
  }

  async buildYear(){
    const response=await fetch(new URL('../vendor/three-r180/helvetiker_bold.typeface.json',import.meta.url));if(!response.ok)throw Error('Campaign font unavailable');
    const font=new FontLoader().parse(await response.json());
    const geometry=new TextGeometry('2027',{font,size:1.28,depth:.19,curveSegments:5,bevelEnabled:true,bevelThickness:.045,bevelSize:.035,bevelSegments:2});geometry.center();
    this.year=this.mesh(geometry,[this.metal(0x9adfff,.12),this.metal(0x2372b9,.2)],this.groups.year);this.year.rotation.x=-.06;this.year.rotation.y=-.08;
    this.yearGlow=this.glow(0x298fff,6);this.yearGlow.position.z=-.8;this.groups.year.add(this.yearGlow);
    this.yearGlints=[];
    for(const [x,y] of [[-2.05,.53],[1.95,-.32]]){
      const star=new THREE.Group();star.position.set(x,y,.8);this.groups.year.add(star);
      const material=new THREE.MeshBasicMaterial({color:0xe9faff,transparent:true,opacity:.95,depthWrite:false,blending:THREE.AdditiveBlending});
      for(let n=0;n<4;n++){const ray=this.mesh(new THREE.PlaneGeometry(n%2?.018:.026,n%2?.55:.85),material,star);ray.rotation.z=n*Math.PI/4;}
      star.add(this.glow(0x8fd5ff,1.1));this.yearGlints.push(star);
    }
    const trails=new THREE.BufferGeometry();trails.setAttribute('position',new THREE.BufferAttribute(new Float32Array(60*2*3),3));
    this.yearSparks=new THREE.LineSegments(trails,new THREE.LineBasicMaterial({color:0xb4eaff,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));this.groups.year.add(this.yearSparks);
  }

  buildParticles(){
    const positions=new Float32Array(72*3);for(let n=0;n<72;n++){positions[n*3]=(Math.random()-.5)*9;positions[n*3+1]=(Math.random()-.5)*3.4;positions[n*3+2]=-2-Math.random()*2;}
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.BufferAttribute(positions,3));
    this.particles=new THREE.Points(geometry,new THREE.PointsMaterial({map:this.glowTexture,color:0xbde4ff,size:.08,transparent:true,opacity:.8,depthWrite:false,blending:THREE.AdditiveBlending}));this.scene.add(this.particles);
    const sparkPositions=new Float32Array(90*3);this.fireworkGeometry=new THREE.BufferGeometry();this.fireworkGeometry.setAttribute('position',new THREE.BufferAttribute(sparkPositions,3));
    this.fireworks=new THREE.Points(this.fireworkGeometry,new THREE.PointsMaterial({map:this.glowTexture,color:0xb4e4ff,size:.09,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));this.scene.add(this.fireworks);
  }

  animate(time){
    const t=time%12;
    const sceneName=t<2?'ball':t<4?'glasses':t<7?'city':'year';
    for(const [name,group] of Object.entries(this.groups))group.visible=name===sceneName;
    this.root.dataset.ny27Scene=sceneName;
    const start=sceneName==='ball'?0:sceneName==='glasses'?2:sceneName==='city'?4:7;
    const end=sceneName==='ball'?2:sceneName==='glasses'?4:sceneName==='city'?7:12;
    const local=t-start,entrance=ease(local/.35),exit=ease((end-t)/.35),scale=.86+.14*Math.min(entrance,exit);
    this.host.style.opacity=String(Math.min(entrance,exit));
    const group=this.groups[sceneName];group.scale.setScalar(scale*.82);group.position.z=-1.2*(1-Math.min(entrance,exit));
    this.camera.position.x=Math.sin(time*.35)*.08;this.camera.lookAt(0,.05,0);
    if(sceneName==='ball'){
      this.ball.rotation.y=local*.65;this.ball.rotation.z=.12;this.ball.position.y=Math.sin(local*2)*.055;
      this.beams.forEach((beam,n)=>{beam.rotation.z=n*Math.PI/4+time*.25;beam.material.opacity=.04+.09*Math.sin(local*3+n)**2;});
    }else if(sceneName==='glasses'){
      const together=ease(local/.65)*(1-ease((local-1.3)/.6));
      this.glasses.forEach(({pivot,side})=>{pivot.position.set(side*(1.8-together*1.08),-.05,0);pivot.rotation.z=side*(.05+together*.27);pivot.rotation.y=-side*.18;});
      const flash=Math.max(0,1-Math.abs(local-.73)/.23);this.starburst.visible=flash>0;this.starburst.scale.setScalar(.3+flash*.8);this.starburst.rotation.z=local*.15;
    }else if(sceneName==='city'){
      this.cityBuildings.position.y=-.7*(1-ease(local/.6));this.cityBuildings.rotation.y=Math.sin(local*.5)*.1;this.clockHand.rotation.z=-.5+local*.14;
    }else{
      this.year.position.y=Math.sin(local*1.4)*.05;this.year.rotation.y=-.12+Math.sin(local*.6)*.1;this.yearGlow.material.opacity=.3+.1*Math.sin(local*2);
      this.yearGlints.forEach((star,n)=>{const pulse=Math.exp(-Math.pow((local-.6-n*.36)%1.9,2)/.035);star.scale.setScalar(.12+pulse*.9);star.rotation.z=local*.18;});
      const age=(Math.max(0,local-.28))%1.85,positions=this.yearSparks.geometry.attributes.position;
      for(let n=0;n<60;n++){
        const side=n<30?-1:1,angle=(n%30)/30*TAU,radius=.15+age*1.1,tail=Math.max(.05,radius-.16);
        positions.setXYZ(n*2,side*1.9+Math.cos(angle)*tail,.25+Math.sin(angle)*tail-age*age*.12,.5);
        positions.setXYZ(n*2+1,side*1.9+Math.cos(angle)*radius,.25+Math.sin(angle)*radius-age*age*.12,.5);
      }
      positions.needsUpdate=true;this.yearSparks.material.opacity=Math.max(0,1-age*.75);
    }
    this.key.position.x=Math.sin(time*.6)*4;this.particles.rotation.z=Math.sin(time*.06)*.035;
    const phase=t-7;this.fireworks.visible=sceneName==='year';
    if(this.fireworks.visible){const age=phase%1.6,radius=.1+age*.7,positions=this.fireworkGeometry.attributes.position;
      for(let n=0;n<90;n++){const burst=Math.floor(n/30),angle=(n%30)/30*TAU;positions.setXYZ(n,(burst-1)*2.45+Math.cos(angle)*radius,.5+Math.sin(angle)*radius-age*age*.16,-1.8);}
      positions.needsUpdate=true;this.fireworks.material.opacity=Math.max(0,.9-age*.6);
    }
    this.renderer.render(this.scene,this.camera);
  }

  resize(){
    const {width,height}=this.host.getBoundingClientRect();if(!width||!height)return;
    this.renderer.setSize(width,height,false);this.camera.aspect=width/height;
    // Use a tighter vertical field on desktop, but keep all objects in mobile frame.
    this.camera.fov=38;this.camera.position.z=Math.max(1.45,3.4/Math.max(this.camera.aspect,.5))/Math.tan(19*Math.PI/180);this.camera.updateProjectionMatrix();
    this.animate(this.elapsed);
  }

  running(){return this.visible&&!this.paused&&!this.motion.matches&&!document.hidden;}
  tick=(now)=>{
    this.frame=0;if(!this.running())return;
    if(now-this.last>=33){this.elapsed+=Math.min((now-this.last)/1000,.08);this.last=now;this.animate(this.elapsed);}
    this.frame=requestAnimationFrame(this.tick);
  };
  sync(){
    this.root.classList.toggle('is-paused',!this.running());this.root.classList.toggle('ny27-reduced',this.motion.matches);
    if(this.running()&&!this.frame){this.last=performance.now();this.frame=requestAnimationFrame(this.tick);}
    if(!this.running()){cancelAnimationFrame(this.frame);this.frame=0;}
  }
  connect(){
    this.intersection=new IntersectionObserver(entries=>{this.visible=entries[0].isIntersecting;this.sync();},{threshold:.1});this.intersection.observe(this.root);
    this.resizer=new ResizeObserver(()=>this.resize());this.resizer.observe(this.host);
    this.motion.addEventListener('change',()=>this.sync());document.addEventListener('visibilitychange',()=>this.sync());
    this.renderer.domElement.addEventListener('webglcontextlost',event=>{event.preventDefault();this.paused=true;this.sync();this.root.classList.remove('is-webgl');this.root.dataset.ny27Renderer='fallback';});
    window.addEventListener('pagehide',()=>{this.visible=false;this.sync();});window.addEventListener('pageshow',()=>{this.visible=this.root.getBoundingClientRect().bottom>0&&this.root.getBoundingClientRect().top<innerHeight;this.sync();});
    this.resize();this.sync();
  }
}
