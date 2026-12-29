(() => {
  const one = s => document.querySelector(s)
  const results = one('#results')
  const entries = [...results.children]
  const filters = [...one('#filters').querySelectorAll('select')]
  const search = one('#search')
  const order = one('#sort')
  const langLink = one('.langs a')
  const other = langLink.getAttribute('href')
  const toggler = one('#filter-toggle')
  const collate = new Intl.Collator(document.documentElement.lang, {numeric:true, sensitivity:'base'})
  const clean = value => value.normalize('NFC').toLowerCase().replace(/['’ʼ‘]/gu,'').replace(/[^\p{L}\p{N}+#]+/gu,' ').trim()
  const terms = new Map(entries.map(el => [el, clean(el.dataset.search)]))
  const params = new URLSearchParams(location.hash.startsWith('#?') ? location.hash.slice(2) : '')
  let list = params.get('view') === 'list'
  let sortKey = 'newest'

  function render() {
    const words = clean(search.value).split(' ').filter(Boolean)
    const active = filters.filter(el => el.value)
    if (sortKey !== order.value) {
      const sorted = entries.slice()
      if (order.value === 'title') sorted.sort((a,b) => collate.compare(a.dataset.title, b.dataset.title))
      if (order.value === 'year') sorted.sort((a,b) => Number(b.dataset.year) - Number(a.dataset.year))
      results.append(...sorted)
      sortKey = order.value
    }
    let found = 0
    for (const entry of entries) {
      const matches = active.every(el => {
        const value = entry.dataset[el.id]
        return value === el.value || (el.id === 'language' && value === 'bilingual')
      })
      entry.hidden = !matches || !words.every(w => terms.get(entry).includes(w))
      if (!entry.hidden) ++found
    }
    one('#count').textContent = found === entries.length ? found : found + ' / ' + entries.length
    one('#empty').hidden = found !== 0
    one('#filter-number').textContent = active.length ? '(' + active.length + ')' : ''
    results.classList.toggle('list', list)
    one('#list-view').setAttribute('aria-pressed',String(list))
    one('#grid-view').setAttribute('aria-pressed',String(!list))
    const state = new URLSearchParams()
    if (search.value) state.set('q',search.value)
    for (const el of active) state.set(el.id,el.value)
    if (order.value !== 'newest') state.set('sort',order.value)
    if (list) state.set('view','list')
    const hash = state.toString() ? '#?' + state : ''
    langLink.setAttribute('href',other + hash)
    if (hash || location.hash.startsWith('#?')) {
      try { history.replaceState(null,'',location.href.split('#')[0] + hash) } catch {}
    }
  }

  function reset() {
    search.value = ''
    for (const control of filters) control.value = ''
    order.value = 'newest'
    render()
  }

  for (const el of [...filters,order]) {
    const value = params.get(el.id)
    if (value && [...el.options].some(o => o.value === value)) el.value = value
    el.addEventListener('change', render)
  }
  search.value = (params.get('q') || '').slice(0,160)
  search.addEventListener('input',render)
  one('#grid-view').onclick = () => { list = false; render() }
  one('#list-view').onclick = () => { list = true; render() }
  one('#reset').onclick = reset
  one('#show-all').onclick = () => { reset(); search.focus() }
  toggler.onclick = () => {
    const expanded = one('#filters').classList.toggle('expanded')
    toggler.setAttribute('aria-expanded', String(expanded))
  }
  one('#controls').hidden = false
  one('.tools').hidden = false
  render()
})()
