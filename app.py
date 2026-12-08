from relatorio import Relatorio
import plotly
from flask import send_from_directory
import atexit
import os
from flask import Flask, render_template, request, redirect, url_for, flash, session
from dados_no_json import RepositorioJSON
from conta import brl, ler_valor, ContaPoupanca


# monta o flask e carrega o banco antes de abrir as páginas
def criar_app(caminho_dados=None):
    app = Flask(__name__)
    app.secret_key = os.environ.get('ARASAKA_SECRET_KEY') or os.urandom(32)
    app.config['ADMIN_SENHA'] = 'arasaka'
    if caminho_dados is None:
        pasta_projeto = os.path.dirname(__file__)
        caminho_dados = os.path.join(pasta_projeto, 'dados_locais.json')
    repositorio = RepositorioJSON(caminho_dados)
    banco = repositorio.carregar()
    if len(banco.listar_agencias()) == 0:
        banco.cadastrar_agencia('001', 'Agência Central', 'São Cristóvão')
    # deixa o banco e o arquivo acessíveis nos testes também
    app.banco = banco
    app.repositorio = repositorio
    app.add_template_filter(brl, 'brl')

    # eessas funções ajudam a conferir o acesso às páginas.
    # pega o número da conta e procura no banco.
    def conta_logada():
        return banco.buscar_conta(session.get('numero'))
 # essas duas funcoes de abaixo mostram uma mensagem e redirecionam para a tela de entrada quando alguém tenta acessar uma página sem estar autenticado
    def exigir_login():
        flash('Entre na sua conta para continuar.', 'erro')
        return redirect(url_for('entrar'))

    def exigir_gerencia():
        flash('Entre na gerência para continuar.', 'erro')
        return redirect(url_for('admin_entrar'))

   

    @app.route('/')
    def index():
        return render_template('index.html', pagina='inicio')

    @app.route('/ajuda')
    def ajuda():
        return render_template('index.html', pagina='ajuda')

    # pega os campos do formulário e pede pro banco abrir a conta
    @app.route('/abrir-conta', methods=['GET', 'POST'])
    def abrir_conta():
        if request.method == 'POST':
            conta, mensagem = banco.abrir_conta(
                request.form.get('nome', ''), request.form.get('cpf', ''),
                request.form.get('codigo_agencia', ''), request.form.get('login', ''),
                request.form.get('senha', ''), request.form.get('tipo', ''))
            if conta is None:
                flash(mensagem, 'erro')
            else:
                flash('Conta ' + str(conta.numero) + ' aberta! Entre com seu login e senha.', 'ok')
                return redirect(url_for('entrar'))
        return render_template('abrir_conta.html', agencias=banco.listar_agencias(), pagina='abrir')
        
# associa um endereço do site a uma função Python
    @app.route('/entrar', methods=['GET', 'POST'])
    def entrar():
        if request.method == 'POST':
            conta = banco.autenticar(request.form.get('login', ''), request.form.get('senha', ''))
            if conta is None:
                flash('Login ou senha incorretos. Confira e tente novamente.', 'erro')
            else:
                session.clear()
                session['numero'] = conta.numero
                return redirect(url_for('painel'))
        return render_template('entrar.html', pagina='entrar')

    @app.route('/sair')
    def sair():
        session.clear()
        flash('Você saiu da sua conta.', 'ok')
        return redirect(url_for('index'))

    # manda pra página o saldo, os totais e as cinco últimas movimentações
    @app.route('/painel')
    def painel():
        conta = conta_logada()
        if conta is None:
            return exigir_login()
        entradas, saidas = conta.totais_movimentados()
        return render_template('painel.html', conta=conta, pagina='painel',
            entradas=entradas, saidas=saidas, ultimos=conta.consultar_extrato()[-5:][::-1])

    @app.get('/relatorio')
    def relatorio():
        conta = conta_logada()
        if conta is None:
            return exigir_login()
        dados = Relatorio(conta).gerar()
        return render_template('relatorio.html', conta=conta, dados=dados)

    @app.get('/admin/contas/<numero>/relatorio')
    def admin_relatorio(numero):
        if not session.get('admin'):
            return exigir_gerencia()
        conta = banco.buscar_conta(numero)
        if conta is None:
            flash('Conta não encontrada.', 'erro')
            return redirect(url_for('admin_contas'))
        return render_template('relatorio.html', conta=conta, dados=Relatorio(conta).gerar(),
                               gerencia=True, pagina='contas')

    @app.get('/graficos/plotly.js')
    def plotly_js():
        return send_from_directory(os.path.join(os.path.dirname(plotly.__file__), 'package_data'),
                                   'plotly.min.js')

    @app.post('/minha-conta/apagar')
    def apagar_minha_conta():
        conta = conta_logada()
        if conta is None:
            return exigir_login()
        senha = request.form.get('senha', '')
        autorizada = conta.autenticar(senha)
        if session.get('admin'):
            autorizada = senha == app.config['ADMIN_SENHA']
        if not autorizada:
            flash('Senha de confirmação incorreta.', 'erro')
        elif banco.apagar_conta(conta.numero):
            session.pop('numero', None)
            flash('Conta ' + conta.numero + ' apagada.', 'ok')
            return redirect(url_for('admin_contas' if session.get('admin') else 'index'))
        else:
            flash('Para apagar a conta, primeiro deixe o saldo zerado.', 'erro')
        return redirect(url_for('painel'))

    @app.route('/rendimento', methods=['POST'])
    def aplicar_rendimento():
        conta = conta_logada()
        if conta is None:
            return exigir_login()
        if not isinstance(conta, ContaPoupanca):
            flash('O rendimento mensal está disponível apenas na poupança.', 'erro')
        else:
            rendimento = conta.aplicar_rendimento()
            if rendimento > 0:
                flash('Rendimento do mês aplicado: ' + brl(rendimento) + '.', 'ok')
            else:
                flash('O rendimento deste mês já foi aplicado ou o saldo ainda não gera rendimento.', 'erro')
        return redirect(url_for('painel'))

    # olha qual operação veio do formulario, confere os dados e chama o método da conta
    @app.route('/operacoes', methods=['GET', 'POST'])
    def operacoes():
        conta = conta_logada()
        if conta is None:
            return exigir_login()
        if request.method == 'POST':
            operacao = request.form.get('operacao', '')
            valor = ler_valor(request.form.get('valor', ''))
            senha = request.form.get('senha', '')
            if session.get('admin'):
                senha_correta = senha == app.config['ADMIN_SENHA']
            else:
                senha_correta = conta.autenticar(senha)
            if operacao not in ['depositar', 'sacar', 'transferir']:
                flash('Escolha uma operação disponível.', 'erro')
            elif valor is None or valor <= 0:
                flash('Digite um valor maior que zero, com até duas casas decimais e sem milhar.', 'erro')
            elif operacao != 'depositar' and not senha_correta:
                flash('Senha de confirmação incorreta. Nenhum valor foi movimentado.', 'erro')
            elif operacao == 'depositar':
                if conta.depositar(valor):
                    flash('Depósito de ' + brl(valor) + ' realizado.', 'ok')
                else:
                    flash('Não foi possível realizar o depósito.', 'erro')
            elif operacao == 'sacar':
                if conta.sacar(valor):
                    flash('Saque de ' + brl(valor) + ' realizado.', 'ok')
                else:
                    flash('Saldo insuficiente para este saque.', 'erro')
            else:
                texto = request.form.get('destino', '').strip()
                destino = banco.buscar_conta(texto)
                if destino is None:
                    flash('Conta de destino não encontrada. Confira o número.', 'erro')
                elif destino is conta:
                    flash('Escolha uma conta diferente da sua para transferir.', 'erro')
                elif banco.transferir(conta.numero, destino.numero, valor):
                    flash(brl(valor) + ' transferidos para ' + destino.cliente.nome +
                          ' · Conta ' + str(destino.numero) + '.', 'ok')
                else:
                    flash('Saldo insuficiente para esta transferência.', 'erro')
            return redirect(url_for('operacoes', acao=operacao if operacao in
                ['depositar', 'sacar', 'transferir'] else 'depositar'))
        return render_template('operacoes.html', conta=conta, pagina='operacoes')

    @app.route('/extrato')
    def extrato():
        conta = conta_logada()
        if conta is None:
            return exigir_login()

        return mostrar_extrato(conta, 'extrato')

    @app.post('/admin/contas/<numero>/entrar')
    def admin_abrir_conta(numero):
        if not session.get('admin'):
            return exigir_gerencia()
        if banco.buscar_conta(numero) is None:
            flash('Conta não encontrada.', 'erro')
            return redirect(url_for('admin_contas'))
        session['numero'] = numero
        return redirect(url_for('painel'))

    @app.post('/admin/contas/<numero>/apagar')
    def admin_apagar_conta(numero):
        if not session.get('admin'):
            return exigir_gerencia()
        if banco.apagar_conta(numero):
            flash('Conta ' + numero + ' apagada.', 'ok')
        else:
            flash('Confira se a conta existe e se o saldo está zerado.', 'erro')
        return redirect(url_for('admin_contas'))

    @app.route('/admin/contas/<numero>/extrato')
    def admin_extrato(numero):
        if not session.get('admin'):
            return exigir_gerencia()

        conta = banco.buscar_conta(numero)
        if conta is None:
            flash('Conta não encontrada.', 'erro')
            return redirect(url_for('admin_contas'))

        return mostrar_extrato(conta, 'contas')

    def mostrar_extrato(conta, pagina):
        filtro = request.args.get('tipo', '')
        linhas = []

        # Percorre de trás pra frente pra mostrar o mais recente primeiro.
        for movimento in conta.consultar_extrato()[::-1]:
            if filtro == '':
                linhas.append(movimento)
            elif filtro == 'entradas' and movimento.entrada():
                linhas.append(movimento)
            elif filtro == 'saidas' and not movimento.entrada():
                linhas.append(movimento)

        return render_template(
            'extrato.html',
            conta=conta,
            linhas=linhas,
            filtro=filtro,
            pagina=pagina
        )

    @app.route('/admin/entrar', methods=['GET', 'POST'])
    def admin_entrar():
        if request.method == 'POST':
            if request.form.get('senha', '') == app.config['ADMIN_SENHA']:
                session.clear()
                session['admin'] = True
                return redirect(url_for('admin'))
            flash('Senha da gerência incorreta.', 'erro')
        return render_template('admin_entrar.html', pagina='gerencia')

    # a gerência vê os totais, mas precisa entrar com a senha dela primeiro
    @app.route('/admin')
    def admin():
        if not session.get('admin'):
            return exigir_gerencia()
        return render_template('admin.html', pagina='admin',
            qtd_clientes=len(banco.listar_clientes()), qtd_contas=len(banco.listar_contas()),
            qtd_agencias=len(banco.listar_agencias()), total=banco.montante_total(),
            por_agencia=banco.resumo_agencias())

    @app.route('/admin/agencias')
    def admin_agencias():
        if not session.get('admin'):
            return exigir_gerencia()
        return render_template('admin_agencias.html', agencias=banco.listar_agencias(), pagina='agencias')

    @app.route('/admin/clientes')
    def admin_clientes():
        if not session.get('admin'):
            return exigir_gerencia()
        return render_template('admin_clientes.html', clientes=banco.listar_clientes(), pagina='clientes')

    @app.route('/admin/contas')
    def admin_contas():
        if not session.get('admin'):
            return exigir_gerencia()
        session.pop('numero', None)
        filtro = request.args.get('cpf', '').strip()
        return render_template('admin_contas.html', contas=banco.listar_contas(filtro),
                               filtro=filtro, pagina='contas')

    return app


app = criar_app(os.environ.get('ARASAKA_DADOS'))
atexit.register(app.repositorio.salvar, app.banco)

if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)
