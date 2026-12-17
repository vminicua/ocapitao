(function () {
  'use strict'
  const caixa = document.getElementById('ocap-marcar')
  if (!caixa) return
  const api = window.OCAPITAO.api
  const semana = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb']
  const semanaLonga = ['domingo', 'segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado']
  const mes = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
  let pedido = 0

  /** Cria um elemento; o texto entra sempre como texto, nunca como HTML. */
  function el(nome, atributos, ...filhos) {
    const novo = document.createElement(nome)
    for (const [chave, valor] of Object.entries(atributos || {})) {
      if (valor === true) novo.setAttribute(chave, '')
      else if (valor !== false && valor != null) novo.setAttribute(chave, valor)
    }
    novo.append(...filhos.filter((filho) => filho != null && filho !== ''))
    return novo
  }
  const data = (dia) => new Date(dia + 'T12:00:00')
  const porExtenso = (dia) => `${semanaLonga[data(dia).getDay()]}, ${data(dia).getDate()} de ${mes[data(dia).getMonth()]}`
  const preco = (valor, moeda) => `${Number(valor).toFixed(valor % 1 ? 2 : 0).replace('.', ',')} ${moeda}`
  const ligar = (telefone) => el('a', { href: 'tel:' + telefone.replace(/[^\d+]/g, '') }, telefone)
  const opcao = (nome, valor, conteudo, extra) => el('label', { class: 'ocap-opcao' }, el('input', { type: 'radio', name: nome, value: valor, ...extra }), el('span', {}, ...conteudo))

  async function pedir(caminho, opcoes) {
    let resposta
    try {
      resposta = await fetch(api + caminho, { cache: 'no-store', ...opcoes })
    } catch {
      throw new Error('Sem ligação à internet. Verifique e tente outra vez.')
    }
    const corpo = await resposta.json().catch(() => ({}))
    if (!resposta.ok) throw Object.assign(new Error(corpo.message || 'O site não respondeu. Tente outra vez.'), { estado: resposta.status })
    return corpo
  }

  function fechado(telefone, mensagem) {
    caixa.replaceChildren(el('p', { class: 'ocap-aviso', role: 'status' }, mensagem, ...(telefone ? [' Ligue para ', ligar(telefone), '.'] : [])))
  }

  function montar(dados) {
    const pedidos = new URLSearchParams(location.search)
    const escolhido = pedidos.get('servico')
    let horaPedida = pedidos.get('inicio')
    const grupos = new Map()
    dados.servicos.forEach((servico) => grupos.set(servico.categoria, [...(grupos.get(servico.categoria) || []), servico]))
    const temEscolhido = dados.servicos.some((servico) => servico.id === escolhido)

    const grupo = (titulo, aberto, ...conteudo) => el('details', { open: aberto }, el('summary', {}, titulo), el('div', { class: 'ocap-servicos' }, ...conteudo))
    const tituloServico = el('summary', {})
    const servicos = el('details', { class: 'ocap-opcional' }, tituloServico,
      el('div', { class: 'ocap-servicos' }, opcao('servico', '', ['Digo na barbearia'], { checked: !temEscolhido })),
      ...[...grupos].map(([categoria, lista]) => grupo(categoria, lista.some((servico) => servico.id === escolhido), ...lista.map((servico) =>
        opcao('servico', servico.id, [
          el('span', {}, servico.nome, el('small', {}, `Cerca de ${servico.minutos} min.${servico.descricao ? ' ' + servico.descricao : ''}`)),
          el('em', {}, preco(servico.preco, dados.moeda)),
        ], { checked: servico.id === escolhido })))))
    const barbeiros = el('fieldset', { hidden: dados.barbeiros.length < 2 }, el('legend', {}, 'Barbeiro'), el('div', { class: 'ocap-linha' },
      opcao('barbeiro', '', ['Qualquer um'], { checked: true }), ...dados.barbeiros.map((barbeiro) => opcao('barbeiro', barbeiro.id, [barbeiro.nome]))))
    const abertos = dados.dias.filter(({ aberto }) => aberto).map(({ dia }) => dia)
    const primeiroDia = abertos.includes(pedidos.get('dia')) ? pedidos.get('dia') : abertos[0]
    const horas = el('div', { class: 'ocap-horas', 'aria-live': 'polite' })
    const dias = el('fieldset', {}, el('legend', {}, 'Dia e hora'), el('div', { class: 'ocap-dias', role: 'group', 'aria-label': 'Dia' }, ...dados.dias.map(({ dia, aberto }, indice) =>
      opcao('dia', dia, [indice === 0 ? 'hoje' : semana[data(dia).getDay()], el('b', {}, String(data(dia).getDate())), aberto ? mes[data(dia).getMonth()].slice(0, 3) : 'fechado'], { disabled: !aberto, checked: dia === primeiroDia, 'aria-label': porExtenso(dia) }))), horas)
    const resumo = el('p', { class: 'ocap-resumo', 'aria-live': 'polite' })
    const erro = el('p', { class: 'ocap-erro', role: 'alert' })
    const botao = el('button', { class: 'ocap-botao', type: 'submit' }, 'Marcar hora')
    const pessoa = el('fieldset', {}, el('legend', {}, 'Os seus dados'),
      el('label', { class: 'ocap-campo' }, 'Nome', el('input', { name: 'nome', autocomplete: 'name', maxlength: 100 })),
      el('label', { class: 'ocap-campo' }, 'Telefone', el('input', { name: 'telefone', type: 'tel', inputmode: 'tel', autocomplete: 'tel', maxlength: 25 }), el('small', {}, 'Só para falarmos consigo sobre esta marcação.')),
      servicos,
      el('div', { class: 'ocap-armadilha', 'aria-hidden': 'true' }, el('label', {}, 'Não preencher', el('input', { name: 'apelido2', tabindex: -1, autocomplete: 'off' }))),
      resumo, erro, botao)
    const formulario = el('form', { novalidate: true }, barbeiros, dias, pessoa)
    const valor = (nome) => new FormData(formulario).get(nome) || ''

    function mostrarResumo() {
      const servico = dados.servicos.find((item) => item.id === valor('servico'))
      tituloServico.textContent = servico ? `Serviço: ${servico.nome} (mudar)` : 'Escolher já o serviço (opcional)'
      const hora = formulario.querySelector('input[name=inicio]:checked')
      const quando = hora ? `${porExtenso(valor('dia'))}, às ${hora.dataset.hora}` : ''
      resumo.textContent = !hora ? '' : servico ? `${servico.nome}, ${quando}. ${preco(servico.preco, dados.moeda)}.` : `${quando[0].toUpperCase()}${quando.slice(1)}.`
    }

    /** Ao abrir a página salta os dias já cheios, para mostrar logo horas livres. */
    async function verHoras(saltar = 0) {
      const meu = ++pedido
      const antes = valor('inicio') || horaPedida
      if (!valor('dia')) {
        horas.replaceChildren(el('p', {}, 'Escolha o dia para ver as horas livres.'))
        return
      }
      horas.replaceChildren(el('p', {}, 'A ver as horas livres…'))
      mostrarResumo()
      try {
        const resposta = await pedir('horas?' + new URLSearchParams({ servico: valor('servico'), barbeiro: valor('barbeiro'), dia: valor('dia') }))
        if (meu !== pedido) return
        const seguinte = abertos[abertos.indexOf(valor('dia')) + 1]
        if (!resposta.horas.length && saltar && seguinte) {
          formulario.querySelector(`[name=dia][value="${seguinte}"]`).checked = true
          return verHoras(saltar - 1)
        }
        horaPedida = null
        horas.replaceChildren(...(resposta.horas.length
          ? resposta.horas.map(({ inicio, hora }) => opcao('inicio', inicio, [hora], { 'data-hora': hora, checked: String(inicio) === antes }))
          : [el('p', {}, 'Já não há horas livres neste dia. Experimente outro dia ou outro barbeiro.')]))
        mostrarResumo()
      } catch (falha) {
        if (meu === pedido) horas.replaceChildren(el('p', {}, falha.message))
      }
    }

    formulario.addEventListener('change', (evento) => {
      erro.textContent = ''
      if (['servico', 'barbeiro', 'dia'].includes(evento.target.name)) verHoras()
      else mostrarResumo()
    })
    formulario.addEventListener('submit', async (evento) => {
      evento.preventDefault()
      const falta = [['dia', 'Escolha o dia.'], ['inicio', 'Escolha a hora.'], ['nome', 'Escreva o seu nome.'], ['telefone', 'Escreva o seu telefone.']].find(([nome]) => !valor(nome).trim())
      if (falta) {
        erro.textContent = falta[1]
        const campo = formulario.querySelector(`[name=${falta[0]}]:not(:disabled)`)
        if (campo) campo.focus()
        return
      }
      erro.textContent = ''
      botao.disabled = true
      botao.textContent = 'A marcar…'
      try {
        const feito = await pedir('marcacoes', {
          method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-Capitao': '1' },
          body: JSON.stringify({ ...Object.fromEntries(new FormData(formulario)), bilhete: dados.bilhete }),
        })
        const fim = el('div', { class: 'ocap-feito', tabindex: -1, role: 'status' }, el('h2', {}, 'Hora marcada'),
          el('p', {}, [feito.servico, porExtenso(feito.dia), `às ${feito.hora}`].filter(Boolean).join(', ').replace(/^./, (letra) => letra.toUpperCase()) + (feito.barbeiro ? `, com ${feito.barbeiro}.` : '.')),
          el('p', {}, ...(dados.telefone ? ['Se não puder vir, avise-nos pelo ', ligar(dados.telefone), '.'] : ['Se não puder vir, avise-nos.'])))
        caixa.replaceChildren(fim)
        fim.focus()
        fim.scrollIntoView({ block: 'center' })
      } catch (falha) {
        botao.disabled = false
        botao.textContent = 'Marcar hora'
        if (falha.estado === 409) await verHoras()
        erro.textContent = falha.message
      }
    })
    caixa.replaceChildren(formulario)
    verHoras(6)
  }

  pedir('catalogo')
    .then((dados) => (dados.aberto ? montar(dados) : fechado(dados.telefone, 'Neste momento não é possível marcar pelo site.')))
    .catch((falha) => fechado('', falha.message))
})()
