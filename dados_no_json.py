import json
import os
from conta import Banco, Movimentacao


# essa classe cuida de salvar e carregar, pra não misturar isso com as operações
class RepositorioJSON:
    def __init__(self, caminho):
        self.caminho = caminho

    # transforma os objetos em dicionários e salva tudo no mesmo arquivo
    def salvar(self, banco):
        clientes, agencias, contas = [], [], []
        for cliente in banco.listar_clientes():
            clientes.append(cliente.para_dicionario())
        for agencia in banco.listar_agencias():
            agencias.append(agencia.para_dicionario())
        for conta in banco.listar_contas():
            contas.append(conta.para_dicionario())
        # esse 2 só avisa que os valores já estão em centavos, diferente do json antigo
        dados = {'versao': 2, 'clientes': clientes, 'agencias': agencias, 'contas': contas}
        with open(self.caminho, 'w', encoding='utf-8') as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)

    # abre o arquivo e reconstrói o banco; se ainda não tem arquivo, começa vazio
    def carregar(self):
        banco = Banco('Arasaka Bank')
        dados = None
        caminho_leitura = self.caminho
        if not os.path.exists(caminho_leitura) and os.path.basename(caminho_leitura) == 'dados_locais.json':
            caminho_legado = os.path.join(os.path.dirname(os.path.abspath(caminho_leitura)), 'dados.json')
            if os.path.exists(caminho_legado):
                caminho_leitura = caminho_legado
        if os.path.exists(caminho_leitura) and os.path.getsize(caminho_leitura) > 0:
            with open(caminho_leitura, 'r', encoding='utf-8') as arquivo:
                dados = json.load(arquivo)

        # o arquivo do professor fica local, porque tem dados pessoais dos clientes
        pasta = os.path.dirname(os.path.abspath(self.caminho))
        caminho_professor = os.path.join(pasta, 'dados_bancarios.json')
        banco_vazio = dados is None or dados == [[], [], []]
        if not banco_vazio and type(dados) == dict:
            banco_vazio = (len(dados.get('clientes', [])) == 0 and
                           len(dados.get('agencias', [])) == 0 and
                           len(dados.get('contas', [])) == 0)
        usa_dados_do_professor = os.path.basename(self.caminho) in [
            'dados_locais.json', 'dados.json'
        ]
        if banco_vazio and usa_dados_do_professor and os.path.exists(caminho_professor):
            with open(caminho_professor, 'r', encoding='utf-8') as arquivo:
                dados_professor = json.load(arquivo)
            banco.importar_dados_bancarios(dados_professor)
            for conta in banco.listar_contas():
                if conta.tipo == 'poupanca':
                    conta.completar_rendimentos_historicos()
            # o primeiro salvamento acontece quando o programa fechar
            self.caminho = os.path.join(pasta, 'dados_locais.json')
            return banco

        if dados is None:
            return banco
        # o json antigo era uma lista com três listas dentro, isso aqui então é pra ainda aceitar ele
        antigo = type(dados) == list
        if antigo:
            clientes, agencias, contas = dados
        else:
            clientes, agencias, contas = dados['clientes'], dados['agencias'], dados['contas']
        for cliente in clientes:
            banco.restaurar_cliente(cliente)
        for agencia in agencias:
            banco.cadastrar_agencia(agencia['Codigo da agencia'],
                                    agencia['Nome da agencia'], agencia['Cidade'])
        for dados_conta in contas:
            conta = banco.restaurar_conta(dados_conta)
            if conta is None:
                # se a conta tá com algum problema no arquivo, avisa em vez de sumir com ela
                raise ValueError('Conta inválida no arquivo: ' + str(dados_conta['numero']))
            saldo = dados_conta['saldo']
            if antigo:
                saldo = round(saldo * 100)
            movimentos = []
            for linha in dados_conta.get('extrato', []):
                valor = linha['valor']
                saldo_apos = linha.get('saldo_apos')
                if antigo:
                    valor = round(valor * 100)
                    if saldo_apos is not None:
                        saldo_apos = round(saldo_apos * 100)
                movimentos.append(Movimentacao(linha['tipo'], valor, linha['descricao'],
                                              linha['data'], saldo_apos))
            conta.restaurar_historico(saldo, movimentos)
        return banco
