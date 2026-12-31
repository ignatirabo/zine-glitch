const byId = id => document.getElementById(id)
const canvas = byId('preview'), source = byId('source'), form = byId('controls')
const original = source.getContext('2d', {willReadFrequently:true})
const output = canvas.getContext('2d')
const worker = new Worker(new URL('./worker.js', import.meta.url), {type:'module'})
const save = byId('save')
const status = text => { byId('status').textContent = text }
let serial = 0, busy = false, timer, loadId = 0

// One in-flight edit, plus the latest controls. Avoid building a queue of
// full-sized buffers when the user scrubs through several settings.
function schedule() {
  serial++
  save.disabled = true
  for (const slider of form.querySelectorAll('input[type=range]'))
    slider.previousElementSibling.value = slider.value
  clearTimeout(timer)
  if (!form.checkValidity()) return status('Check the dot size and seed.')
  status('Printing…')
  timer = setTimeout(render, 40)
}
function render() {
  if (busy || !form.checkValidity()) return
  const settings = Object.fromEntries([...new FormData(form)].map(
    ([name,val]) => [name, val === '' ? null : Number(val)]))
  const {width,height} = source
  const rgba = original.getImageData(0,0,width,height).data.buffer
  busy = true
  worker.postMessage({id:serial,width,height,settings,rgba},[rgba])
}

worker.onmessage = ({data}) => {
  busy = false
  clearTimeout(timer)
  if (data.id !== serial) return render()
  if (data.error) return status(data.error)
  const {width,height,rgba,timings} = data
  output.putImageData(new ImageData(new Uint8ClampedArray(rgba),width,height),0,0)
  const ms = Object.entries(timings).filter(([k])=>k.endsWith('_ms'))
    .reduce((sum,[,v])=>sum+v,0)
  status('Worker · '+Math.round(ms)+' ms')
  save.disabled = false
}
worker.onerror = () => status('Worker failed. Check the site files and reload.')

function setImage(name,width,height,draw) {
  if (width*height>24000000 || width>32767 || height>32767)
    throw Error('Choose an image up to 24 MP and 32,767 px per side.')
  canvas.width = source.width = width
  canvas.height = source.height = height
  draw(original)
  byId('dimensions').textContent = width+' × '+height
  byId('name').textContent = name
  schedule()
}

async function openFile(file) {
  if (!file) return
  const id = ++loadId
  status('Opening…')
  try {
    if (!['image/jpeg','image/png','image/bmp','image/webp','image/gif','image/avif'].includes(file.type))
      throw Error('Choose a JPEG, PNG, BMP, WebP, GIF or AVIF.')
    const bitmap = await createImageBitmap(file,{imageOrientation:'from-image'})
    try {
      if (id === loadId)
        setImage(file.name,bitmap.width,bitmap.height,ctx=>ctx.drawImage(bitmap,0,0))
    } finally { bitmap.close() }
  } catch(error) {
    if (id === loadId) status(error.message)
  }
}

byId('open').onclick = () => byId('file').click()
byId('file').onchange = event => {
  openFile(event.target.files[0])
  event.target.value = ''
}
window.ondragover = event => event.preventDefault()
window.ondrop = event => {
  event.preventDefault()
  openFile(event.dataTransfer.files[0])
}
form.oninput = schedule
form.onreset = () => queueMicrotask(schedule)
form.onsubmit = event => event.preventDefault()

function toggle(id,callback) {
  const btn = byId(id)
  btn.onclick = () => {
    const active = btn.getAttribute('aria-pressed') !== 'true'
    btn.setAttribute('aria-pressed',String(active))
    callback(active)
  }
}
toggle('compare',active => {
  source.hidden = !active
  canvas.hidden = active
})
toggle('zoom',active => byId('paper').classList.toggle('full',active))
save.onclick = () => {
  const name = byId('name').textContent.replace(/\.[^.]+$/,'')
  canvas.toBlob(blob => {
    if (!blob) return status('Could not encode PNG.')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = name+'_glitched.png'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),10000)
  },'image/png')
}

// A synthetic test print with flat areas, fine edges and slow gradients.
setImage('Last light',960,640,ctx=>{
  const sky = ctx.createLinearGradient(0,0,0,640)
  sky.addColorStop(0,'#4f75b3')
  sky.addColorStop(.5,'#ffa170')
  sky.addColorStop(1,'#ffedaf')
  ctx.fillStyle = sky
  ctx.fillRect(0,0,960,640)
  ctx.fillStyle = '#fff6d3'
  ctx.beginPath()
  ctx.arc(628,245,114,0,Math.PI*2)
  ctx.fill()
  for (let i=0;i<4;i++) {
    ctx.beginPath()
    ctx.moveTo(0,640)
    for (let x=0;x<=960;x++) {
      const h = 309+i*73+62*Math.sin(x/145+2*i)+34*Math.cos(x/72+i)
        +6*Math.sin(x/13)+1.5*Math.sin(x/2.5)
      ctx.lineTo(x,h)
    }
    ctx.lineTo(960,640)
    const ridge = ctx.createLinearGradient(0,230+i*73,0,610+i*73)
    ridge.addColorStop(0,['#bd766a','#864757','#463756','#222235'][i])
    ridge.addColorStop(1,'#ffba9e')
    ctx.fillStyle = ridge
    ctx.fill()
  }
})
