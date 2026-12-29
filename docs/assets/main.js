const select=s=>document.querySelector(s)
const menu=select('.hamb'),head=select('.head'),model=select('.model')
const pins=model ? [...model.querySelectorAll('.pin')] : []
function setMenu(open){menu.setAttribute('aria-expanded',String(open));head.classList.toggle('open',open)}
function choose(pin){
  pins.forEach(b=>{
    const yes=b===pin
    b.setAttribute('aria-expanded',String(yes))
    document.getElementById(b.getAttribute('aria-controls')).hidden=!yes
  })
}
pins.forEach(b=>b.onclick=()=>choose(b.getAttribute('aria-expanded')==='true'?null:b))
menu.onclick=()=>setMenu(menu.getAttribute('aria-expanded')!=='true')
document.addEventListener('keydown',e=>{if(e.key==='Escape'){choose(null);setMenu(false)}})
document.addEventListener('click',e=>{
  if(!e.target.closest('.pin,.hint'))choose(null)
  if(!e.target.closest('.hamb'))setMenu(false)
})

