/* Ease Health: private local dictation + optional browser read-aloud. */
const EaseVoice = (() => {
'use strict';
let voices=[],ttsEnabled=false,voiceIndex=0;
function initTTS(){
 if(!('speechSynthesis'in window))return;
 const select=document.getElementById('voice-select'),toggle=document.getElementById('voice-toggle');
 function load(){voices=speechSynthesis.getVoices();if(!select)return;select.innerHTML='';voices.forEach((v,i)=>{const o=document.createElement('option');o.value=i;o.textContent=v.name+' ('+v.lang+')';select.appendChild(o);});if(voices.length&&!select.dataset.ready){voiceIndex=Math.max(0,voices.findIndex(v=>v.lang.toLowerCase()==='en-in'));select.value=voiceIndex;select.dataset.ready='1';}}
 load();speechSynthesis.onvoiceschanged=load;
 if(toggle){ttsEnabled=toggle.checked;toggle.addEventListener('change',()=>ttsEnabled=toggle.checked);}
 if(select)select.addEventListener('change',()=>voiceIndex=Number(select.value)||0);
}
function speak(text,cb={}){if(!ttsEnabled||!('speechSynthesis'in window)){if(cb.onEnd)cb.onEnd();return;}const clean=text.replace(/\*\*(.*?)\*\*/g,'$1').replace(/<[^>]*>/g,'').trim();if(!clean){if(cb.onEnd)cb.onEnd();return;}speechSynthesis.cancel();if(cb.onStart)cb.onStart();const u=new SpeechSynthesisUtterance(clean);if(voices[voiceIndex])u.voice=voices[voiceIndex];u.rate=.95;u.pitch=1.08;u.onboundary=e=>{if(e.name==='word'&&cb.onProgress)cb.onProgress(clean.slice(0,e.charIndex+e.charLength));};u.onend=()=>{if(cb.onEnd)cb.onEnd();};u.onerror=()=>{if(cb.onEnd)cb.onEnd();};speechSynthesis.speak(u);}
function speakDirect(t){const was=ttsEnabled;ttsEnabled=true;speak(t);ttsEnabled=was;}
function stopSpeaking(){if('speechSynthesis'in window)speechSynthesis.cancel();}
let recorder=null,stream=null,chunks=[],recording=false,transcribing=false,cancelled=false,consent=false,baseText='',limitTimer=null,durationTimer=null,recordingStartedAt=0;
const el=id=>document.getElementById(id);
function panel(state,title,caption){const p=el('voice-live-panel');if(p){p.hidden=false;p.dataset.state=state;}if(el('voice-live-title'))el('voice-live-title').textContent=title;if(el('voice-live-caption'))el('voice-live-caption').textContent=caption;}
function release(){if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;if(limitTimer)clearTimeout(limitTimer);limitTimer=null;if(durationTimer)clearInterval(durationTimer);durationTimer=null;}
function ui(){const b=el('voice-input-btn');if(!b)return;b.classList.toggle('recording',recording);b.classList.toggle('transcribing',transcribing);b.setAttribute('aria-pressed',String(recording));b.disabled=transcribing;if(recording)panel('recording','Listening…','Speak naturally. Finish when you are done.');if(transcribing)panel('transcribing','Transcribing privately…','Your recording is being processed by the local speech model.');if(!recording&&!transcribing)b.title='Dictate a message privately';}
function initSTT(){const b=el('voice-input-btn');if(!b)return;if((!navigator.mediaDevices||!navigator.mediaDevices.getUserMedia)||!window.MediaRecorder){b.disabled=true;b.title='Audio recording is not supported in this browser.';return;}fetch('/voice/status',{credentials:'same-origin'}).then(r=>r.ok?r.json():Promise.reject()).then(d=>{b.disabled=!d.enabled;b.title=d.enabled?'Dictate a message privately':'Local transcription is not configured yet.';}).catch(()=>{b.disabled=true;b.title='Could not check local transcription status.';});}
async function start(){
 try{
  baseText=el('chat-input')?el('chat-input').value.trimEnd():'';chunks=[];cancelled=false;
  stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
  const types=['audio/webm;codecs=opus','audio/ogg;codecs=opus','audio/mp4'],mime=types.find(t=>MediaRecorder.isTypeSupported(t));
  recorder=mime?new MediaRecorder(stream,{mimeType:mime}):new MediaRecorder(stream);
  recorder.ondataavailable=e=>{if(e.data&&e.data.size)chunks.push(e.data);};
  recorder.onerror=()=>{release();recording=false;transcribing=false;panel('error','Recording interrupted','The microphone recording failed. Please try again.');ui();};
  recorder.onstop=async()=>{
   const blob=new Blob(chunks,{type:recorder.mimeType||'audio/webm'});chunks=[];recorder=null;release();recording=false;
   if(cancelled){transcribing=false;panel('idle','Recording cancelled','No audio was sent for transcription.');ui();return;}
   if(!blob.size){transcribing=false;panel('error','No audio captured','Check your microphone and try again.');ui();return;}
   await transcribe(blob);
  };
  recorder.start(250);recording=true;recordingStartedAt=Date.now();ui();durationTimer=setInterval(()=>{const title=el('voice-live-title');if(title&&recording){const n=Math.floor((Date.now()-recordingStartedAt)/1000);title.textContent='Listening · '+String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');}},1000);limitTimer=setTimeout(()=>{if(recording){panel('recording','Maximum length reached','Finishing your recording…');stopRecording();}},60000);
 }catch(e){release();recording=false;panel('error','Microphone unavailable',(e&&e.name)==='NotAllowedError'?'Microphone permission was denied. Allow access in browser settings.':'Could not start the microphone. Check permissions and try again.');ui();}
}
async function transcribe(blob){
 transcribing=true;ui();
 try{
  const form=new FormData(),ext=blob.type.includes('ogg')?'ogg':blob.type.includes('mp4')?'m4a':'webm';form.append('file',blob,'dictation.'+ext);form.append('language','en');
  const r=await fetch('/voice/transcribe',{method:'POST',body:form,credentials:'same-origin'}),d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.detail||'Local transcription is unavailable. Please try again.');
  const transcript=typeof d.text==='string'?d.text.trim():'';if(!transcript)throw new Error('No speech was recognised. Try speaking closer to your microphone.');
  const input=el('chat-input');if(input){input.value=baseText+(baseText&&!/\s$/.test(baseText)?' ':'')+transcript;input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();}
  panel('ready','Transcript ready','Review and edit the text before sending. Nothing was submitted.');
 }catch(e){panel('error','Transcription failed',e.message||'Please try recording again.');}
 finally{transcribing=false;ui();if(el('voice-input-btn'))el('voice-input-btn').disabled=false;}
}
function toggleRecording(){if(recording){stopRecording();return;}if(transcribing)return;if(!consent){(el('voice-consent-card')&&el('voice-consent-card').classList.add('active'));return;}start();}
function acceptVoiceConsent(){consent=true;(el('voice-consent-card')&&el('voice-consent-card').classList.remove('active'));start();}
function dismissVoiceConsent(){(el('voice-consent-card')&&el('voice-consent-card').classList.remove('active'));}
function stopRecording(){if(recorder&&recorder.state==='recording')recorder.stop();}
function cancelRecording(){if(recording&&recorder){cancelled=true;recorder.stop();}}
function startDirectRecognition(){return false;}function stopDirectRecognition(){}
function init(){initTTS();initSTT();}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
window.toggleVoiceInput=toggleRecording;
return{init,speak,speakDirect,stopSpeaking,toggleRecording,stopRecording,cancelRecording,acceptVoiceConsent,dismissVoiceConsent,startDirectRecognition,stopDirectRecognition,isRecording:()=>recording,isTranscribing:()=>transcribing};
})();