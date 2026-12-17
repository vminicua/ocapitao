# Site O Capitão

O site é um WordPress com Elementor. O plugin `ocapitao-marcacoes` traz os preços, as marcações e a entrada da equipa. O computador da loja liga ao site de minuto a minuto, enquanto a aplicação estiver aberta: vai buscar as marcações novas e envia a agenda, as contas da equipa e as vendas. O site nunca liga ao computador da loja.

## Ligar a loja ao site

1. Faça uma cópia de segurança da base de dados.
2. Abra `Ligar o Site.cmd` e carregue em Enter para aceitar o endereço.
3. Copie o código que aparece. No WordPress, abra o menu **O Capitão**, cole-o em "Código de ligação" e guarde.
4. Volte à janela, carregue em Enter e escolha a password com que o administrador entra no site (mínimo 12 caracteres).
5. Feche e volte a abrir a aplicação.

Nas Configurações da aplicação confirme a morada, o telefone, as horas de abertura e os dias de folga. É daí que o site os tira.

## Quem vê o quê

| Quem | Entra com | Vê |
| --- | --- | --- |
| Barbeiro | Utilizador e PIN da aplicação | Só as suas marcações |
| Administrador | Utilizador da aplicação e password do site | Vendas e resumo por datas |
| Caixa | Não entra | |

Um barbeiro que ainda tenha o PIN inicial por mudar também não entra. Cinco falhas seguidas bloqueiam a conta 15 minutos, e o tempo dobra a cada nova falha, até 24 horas.

## Marcações

O cliente escolhe o dia e a hora e deixa o nome e o telefone. O serviço é opcional. Sem ele, a marcação entra como "Serviço por escolher" e reserva 30 minutos. Escolha o serviço na agenda antes de iniciar o atendimento, porque a caixa não cobra este.

Se a hora tiver sido ocupada na loja antes de a marcação chegar, ela entra na mesma, com "ATENÇÃO" nas notas. Se a loja estiver mais de três dias sem dar sinal, o site deixa de aceitar marcações.

## Redes sociais, revista e mapa

No menu **O Capitão** do WordPress há campos para o Instagram, o Facebook, o TikTok, a revista e a sua capa. Cole os endereços e guarde. O que ficar vazio não aparece no site. Uma revista em PDF carrega-se primeiro em Multimédia, e é o endereço do ficheiro que se cola aqui. O mapa já está no ponto 6HGR+8GQ.

## Outros comandos

- `Ligar o Site.cmd --password`: muda a password do administrador.
- `Ligar o Site.cmd --agora`: troca os dados já.
- `Ligar o Site.cmd --reenviar`: volta a enviar todas as vendas.
- `Ligar o Site.cmd --desligar`: deixa de trocar dados. Para apagar o que já está no site, use "Desligar a loja" no menu O Capitão do WordPress.

## Mudar para ocapitao.co.mz

1. No cPanel, aponte o domínio novo para a pasta `ocapitao` e espere pelo certificado HTTPS.
2. No WordPress, em Opções > Geral, mude os dois endereços para `https://ocapitao.co.mz`.
3. Em Elementor > Ferramentas > Substituir URL, troque o endereço antigo pelo novo.
4. Em Opções > Leitura, tire o visto que pede aos motores de busca para não mostrarem o site.
5. Repita "Ligar a loja ao site" com o endereço novo.

## Testes

- `php wordpress/testes/testar.php` (precisa das extensões sqlite3 e mbstring)
- em `backend`: `python manage.py test website`
