(function () {
  'use strict'
  const caixa = document.getElementById('ocap-area')
  if (!caixa) return
  const api = window.OCAPITAO.api
  const AREAS = { barbershop: 'Barbearia', bar: 'Bar', carwash: 'Lavagem de carros' }
  const METODOS = { cash: 'Dinheiro', card: 'Cartão', mpesa: 'M-Pesa', transfer: 'Transferência', other: 'Outro' }
  const ESTADOS = { pendente: 'Nova, do site', scheduled: 'Por confirmar', confirmed: 'Confirmada', in_progress: 'Em atendimento', completed: 'Concluída', cancelled: 'Cancelada', no_show: 'Faltou' }
  let perfil = null
  let pedido = 0

  /** Cria um elemento; o texto entra sempre como texto, nunca como HTML. */
  function el(nome, atributos, ...filhos) {
    const novo = document.createElement(nome)
    for (const [chave, valor] of Object.entries(atributos || {})) {
      if (chave.startsWith('on')) novo.addEventListener(chave.slice(2), valor)
      else if (valor === true) novo.setAttribute(chave, '')
      else if (valor !== false && valor != null) novo.setAttribute(chave, valor)
    }
    novo.append(...filhos.flat().filter((filho) => filho != null && filho !== ''))
    return novo
  }
  const dinheiro = (valor) => {
    const [inteiro, centimos] = Number(valor).toFixed(2).split('.')
    return `${inteiro.replace(/\B(?=(\d{3})+$)/g, ' ')}${centimos === '00' ? '' : ',' + centimos} ${perfil.moeda}`
  }
  const longa = (dia) => new Date(dia + 'T12:00:00').toLocaleDateString('pt-PT', { weekday: 'long', day: 'numeric', month: 'long' })
  const curta = (dia) => dia.split('-').reverse().join('/')
  function somar(dia, dias) {
    const data = new Date(dia + 'T12:00:00Z')
    data.setUTCDate(data.getUTCDate() + dias)
    return data.toISOString().slice(0, 10)
  }

  async function pedir(caminho, corpo) {
    let resposta
    try {
      resposta = await fetch(api + 'area/' + caminho, {
        method: corpo ? 'POST' : 'GET', cache: 'no-store', credentials: 'same-origin',
        headers: { 'X-Capitao': '1', ...(corpo ? { 'Content-Type': 'application/json' } : {}) }, body: corpo ? JSON.stringify(corpo) : undefined,
      })
    } catch {
      throw new Error('Sem ligação à internet. Verifique e tente outra vez.')
    }
    const dados = await resposta.json().catch(() => ({}))
    if (!resposta.ok) throw Object.assign(new Error(dados.message || 'O site não respondeu. Tente outra vez.'), { estado: resposta.status })
    return dados
  }

  function verEntrada(mensagem) {
    perfil = null
    pedido++
    const erro = el('p', { class: 'ocap-erro', role: 'alert' }, mensagem || '')
    const botao = el('button', { class: 'ocap-botao', type: 'submit' }, 'Entrar')
    const segredo = el('input', { name: 'segredo', type: 'password', autocomplete: 'current-password', required: true, maxlength: 200 })
    const formulario = el('form', { class: 'ocap-entrar' }, el('h2', {}, 'Entrada da equipa'),
      el('label', { class: 'ocap-campo' }, 'Utilizador', el('input', { name: 'utilizador', autocomplete: 'username', autocapitalize: 'none', required: true, maxlength: 200 })),
      el('label', { class: 'ocap-campo' }, 'PIN', segredo, el('small', {}, 'O mesmo da aplicação. O administrador usa a password do site.')),
      erro, botao)
    formulario.addEventListener('submit', async (evento) => {
      evento.preventDefault()
      botao.disabled = true
      erro.textContent = ''
      try {
        perfil = await pedir('entrar', Object.fromEntries(new FormData(formulario)))
        verDentro()
      } catch (falha) {
        erro.textContent = falha.message
        segredo.value = ''
        segredo.focus()
        botao.disabled = false
      }
    })
    caixa.replaceChildren(formulario)
  }

  function verDentro() {
    const vistas = [perfil.contas && ['Contas', verContas], perfil.agenda && ['Marcações', verAgenda]].filter(Boolean)
    const corpo = el('div', {})
    const botoes = vistas.map(([nome, abrir]) => el('button', { class: 'ocap-atalho', type: 'button', onclick: () => mostrar(nome, abrir) }, nome))
    function mostrar(nome, abrir) {
      botoes.forEach((botao) => botao.setAttribute('aria-pressed', String(botao.textContent === nome)))
      abrir(corpo)
    }
    caixa.replaceChildren(
      el('div', { class: 'ocap-area__topo' }, el('h2', {}, perfil.nome), el('button', {
        class: 'ocap-discreto', type: 'button',
        onclick: () => pedir('sair', {}).then(() => verEntrada(), (falha) => verEntrada(falha.message)),
      }, 'Sair')),
      ...(vistas.length > 1 ? [el('div', { class: 'ocap-filtro' }, botoes)] : []), corpo)
    if (vistas.length) mostrar(...vistas[0])
    else corpo.append(el('p', {}, 'Esta conta ainda não tem nada para mostrar aqui.'))
  }

  /** Filtro de datas com atalhos. Chama ver(de, ate) sempre que muda. */
  function comDatas(corpo, atalhos, ver) {
    const de = el('input', { type: 'date', required: true })
    const ate = el('input', { type: 'date', required: true })
    const saida = el('div', { 'aria-live': 'polite' })
    const botoes = atalhos.map(([nome, inicio, fim]) => el('button', { class: 'ocap-atalho', type: 'button', onclick: () => usar(inicio, fim) }, nome))
    async function atualizar() {
      if (!de.value || !ate.value) return
      botoes.forEach((botao, i) => botao.setAttribute('aria-pressed', String(atalhos[i][1] === de.value && atalhos[i][2] === ate.value)))
      const meu = ++pedido
      saida.replaceChildren(el('p', {}, 'A carregar…'))
      try {
        const novo = await ver(de.value, ate.value)
        if (meu === pedido) saida.replaceChildren(...novo)
      } catch (falha) {
        if (meu !== pedido) return
        if (falha.estado === 401) verEntrada(falha.message)
        else saida.replaceChildren(el('p', { class: 'ocap-erro' }, falha.message))
      }
    }
    function usar(inicio, fim) {
      de.value = inicio
      ate.value = fim
      atualizar()
    }
    de.addEventListener('change', atualizar)
    ate.addEventListener('change', atualizar)
    corpo.replaceChildren(el('div', { class: 'ocap-filtro' }, botoes, el('div', { class: 'ocap-datas' }, el('label', { class: 'ocap-campo' }, 'De', de), el('label', { class: 'ocap-campo' }, 'Até', ate))), saida)
    usar(atalhos[0][1], atalhos[0][2])
  }

  const tabela = (colunas, linhas) => el('table', {}, el('thead', {}, el('tr', {}, colunas.map(([nome, classe]) => el('th', { scope: 'col', class: classe }, nome)))), linhas)

  function verAgenda(corpo) {
    const hoje = perfil.hoje
    comDatas(corpo, [['Hoje', hoje, hoje], ['Amanhã', somar(hoje, 1), somar(hoje, 1)], ['Próximos 7 dias', hoje, somar(hoje, 6)]], async (de, ate) => {
      const { marcacoes } = await pedir('agenda?' + new URLSearchParams({ de, ate }))
      if (!marcacoes.length) return [el('p', {}, 'Sem marcações nestas datas.')]
      const dias = [...new Set(marcacoes.map((item) => item.dia))]
      return dias.flatMap((dia) => [
        el('h3', { class: 'ocap-area__dia' }, longa(dia)),
        tabela([['Hora'], ['Cliente'], ['Serviço'], ['Estado']], el('tbody', {}, marcacoes.filter((item) => item.dia === dia).map((item) =>
          el('tr', { class: ['cancelled', 'no_show'].includes(item.estado) ? 'ocap-cancelada' : null },
            el('td', { class: 'ocap-principal' }, `${item.hora} às ${item.fim}`), el('td', {}, item.cliente), el('td', {}, item.servico || 'Serviço por escolher'), el('td', {}, ESTADOS[item.estado] || item.estado))))),
      ])
    })
  }

  function quadro(titulo, linhas) {
    return linhas.length ? el('section', {}, el('h3', {}, titulo), el('dl', {}, linhas.map(([nome, valor]) => el('div', {}, el('dt', {}, nome), el('dd', {}, valor))))) : ''
  }

  function linhaDeVenda(venda) {
    const cancelada = venda.estado === 'cancelled'
    const pago = [venda.metodos.map((metodo) => METODOS[metodo] || metodo).join(', '), Number(venda.divida) > 0 ? `falta ${dinheiro(venda.divida)}` : ''].filter(Boolean).join(', ')
    return el('tr', { class: cancelada ? 'ocap-cancelada' : null },
      el('td', {}, `${curta(venda.dia)}, ${venda.hora}`),
      el('td', { class: 'ocap-principal' }, venda.descricao || AREAS[venda.area] || venda.area),
      el('td', {}, AREAS[venda.area] || venda.area), el('td', {}, venda.vendedor),
      el('td', {}, cancelada ? 'Cancelada' : pago), el('td', { class: 'ocap-valor' }, dinheiro(venda.total)))
  }

  function verContas(corpo) {
    const hoje = perfil.hoje
    const primeiro = hoje.slice(0, 8) + '01'
    const fimPassado = somar(primeiro, -1)
    const atalhos = [['Hoje', hoje, hoje], ['Últimos 7 dias', somar(hoje, -6), hoje], ['Este mês', primeiro, hoje], ['Mês passado', fimPassado.slice(0, 8) + '01', fimPassado]]
    comDatas(corpo, atalhos, async (de, ate) => {
      const ler = (pagina) => pedir('contas?' + new URLSearchParams({ de, ate, pagina }))
      const dados = await ler(1)
      const { resumo } = dados
      const numero = Number(resumo.vendas)
      const linhas = el('tbody', {}, dados.vendas.map(linhaDeVenda))
      let pagina = 1
      const mais = el('button', {
        class: 'ocap-atalho', type: 'button', hidden: !dados.mais, style: 'margin-top:20px',
        onclick: async () => {
          mais.disabled = true
          try {
            const seguinte = await ler(pagina + 1)
            pagina++
            linhas.append(...seguinte.vendas.map(linhaDeVenda))
            mais.hidden = !seguinte.mais
          } catch (falha) {
            if (falha.estado === 401) verEntrada(falha.message)
          }
          mais.disabled = false
        },
      }, 'Ver mais')
      return [
        el('p', { class: 'ocap-total' }, dinheiro(resumo.total)),
        el('p', {}, numero === 1 ? 'em 1 venda' : `em ${numero} vendas${numero ? `, ${dinheiro(resumo.total / numero)} por venda em média` : ''}`),
        el('div', { class: 'ocap-quadros' },
          quadro('Por área', dados.areas.map((area) => [AREAS[area.area] || area.area, dinheiro(area.total)])),
          quadro('Como pagaram', dados.metodos.map((item) => [METODOS[item.metodo] || item.metodo, dinheiro(item.total)])),
          quadro('A ter em conta', [['Por receber', dinheiro(resumo.divida)], ['Descontos', dinheiro(resumo.desconto)], ['Vendas canceladas', String(resumo.canceladas)]])),
        ...(dados.vendas.length ? [el('h3', {}, 'Vendas'), tabela([['Data'], ['O quê'], ['Área'], ['Quem atendeu'], ['Pagamento'], ['Total', 'ocap-valor']], linhas), mais] : []),
        el('p', { class: 'ocap-atualizado' }, dados.atualizado
          ? `Dados da loja de ${new Date(dados.atualizado * 1000).toLocaleString('pt-PT', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}.`
          : 'O computador da loja ainda não enviou dados.'),
      ]
    })
  }

  pedir('eu').then((eu) => {
    if (!eu.nome) return verEntrada()
    perfil = eu
    verDentro()
  }, (falha) => verEntrada(falha.message))
})()
