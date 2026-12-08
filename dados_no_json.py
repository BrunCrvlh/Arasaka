import json
import os
from cliente import limpar_cpf
from conta import Banco, Transacao


# essa classe cuida de salvar e carregar, pra não misturar isso com as operações
class RepositorioJSON:
    def __init__(self, caminho):
        self.caminho = caminho

    # transforma os objetos em dicionários e salva tudo no mesmo arquivo
    def salvar(self, banco):
        agencias = []
        vinculados = set()
        for agencia in banco.listar_agencias():
            clientes = []
            for cliente in agencia.getClientes():
                vinculados.add(cliente.cpf)
                contas = [self.exportar_conta(c) for c in cliente.getContas() if c.agencia is agencia]
                clientes.append({'nome': cliente.nome, 'cpf': cliente.cpf, 'telefone': cliente.telefone,
                                 'email': cliente.email, 'contas': contas})
            agencias.append({'numero': agencia.numero, 'nome': agencia.nome,
                             'endereco': agencia.endereco, 'clientes': clientes})

        dados = {'versao': 4, 'proximo_numero': banco.proximo_numero, 'agencias': agencias,
                 'clientes_sem_agencia': [c.para_dicionario() for c in banco.listar_clientes()
                                         if c.cpf not in vinculados]}
        temporario = str(self.caminho) + '.tmp'
        with open(temporario, 'w', encoding='utf-8') as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(temporario, self.caminho)

    def exportar_conta(self, conta):
        dados = conta.para_dicionario()
        del dados['cpf'], dados['codigo_agencia']
        dados['tipo'] = type(conta).__name__
        for campo in ['saldo', 'limiteChequeEspecial', 'tarifaMensal']:
            if campo in dados:
                dados[campo] /= 100
        dados['transacoes'] = dados.pop('extrato')
        for item in dados['transacoes']:
            item['valor'] /= 100
            if item['saldo_apos'] is not None:
                item['saldo_apos'] /= 100
        return dados

    # abre o arquivo e reconstrói o banco; se ainda não tem arquivo, começa vazio
    def carregar(self):
        banco = Banco('Arasaka Bank')
        pasta = os.path.dirname(os.path.abspath(self.caminho))
        local = self.caminho
        fontes = []
        if os.path.basename(local) == 'dados_locais.json':
            fontes = [os.path.join(pasta, 'dados_bancarios.json'), os.path.join(pasta, 'dados.json')]

        def ler(caminho):
            with open(caminho, encoding='utf-8') as arquivo:
                return json.load(arquivo)

        dados = None
        for caminho in [local] + fontes:
            if os.path.isfile(caminho) and os.path.getsize(caminho):
                dados = ler(caminho)
                if dados and dados != [[], [], []]:
                    break
        if not dados:
            return banco
        if isinstance(dados, dict) and dados.get('versao') == 4:
            banco.importar_dados_bancarios(dados['agencias'], arquivo_local=True)
            banco.proximo_numero = max(banco.proximo_numero, dados['proximo_numero'])
            for cliente in dados.get('clientes_sem_agencia', []):
                banco.restaurar_cliente(cliente)
            return banco
        if isinstance(dados, list) and isinstance(dados[0], dict):
            banco.importar_dados_bancarios(dados)
            for conta in banco.listar_contas():
                if conta.tipo == 'poupanca':
                    conta.completar_rendimentos_historicos()
            return banco

        # Os saldos e extratos vêm do arquivo local. Só recuperamos os vínculos
        # com as agências quando o arquivo foi salvo pela versão antiga.
        if isinstance(dados, dict) and dados.get('versao', 2) < 3:
            for caminho in fontes:
                if os.path.isfile(caminho):
                    origem = ler(caminho)
                    if origem and isinstance(origem, list) and isinstance(origem[0], dict):
                        self.recuperar_agencias(dados, origem)
                        break
        # o json antigo era uma lista com três listas dentro, isso aqui então é pra ainda aceitar ele
        antigo = type(dados) == list
        if antigo:
            clientes, agencias, contas = dados
        else:
            clientes, agencias, contas = dados['clientes'], dados['agencias'], dados['contas']
        for cliente in clientes:
            banco.restaurar_cliente(cliente)
        for agencia in agencias:
            criada = banco.cadastrar_agencia(agencia['Codigo da agencia'],
                                            agencia['Nome da agencia'], agencia['Cidade'])
            for cpf in agencia.get('clientes', []):
                cliente = banco.buscar_cliente(cpf)
                if cliente:
                    criada.adicionarCliente(cliente)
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
                movimentos.append(Transacao(linha['tipo'], valor, linha['descricao'],
                                              linha['data'], saldo_apos))
            conta.restaurar_historico(saldo, movimentos)
        if not antigo:
            banco.proximo_numero = max(banco.proximo_numero, dados.get('proximo_numero', 1))
        return banco

    def recuperar_agencias(self, dados, origem):
        agencias = {a['Codigo da agencia']: a for a in dados['agencias']}
        destinos = {}
        for item in origem:
            codigo = str(item['numero'])
            if codigo not in agencias:
                agencias[codigo] = {'Codigo da agencia': codigo, 'Nome da agencia': item['nome'],
                                   'Cidade': item['endereco']}
            clientes = item.get('clientes', [])
            agencias[codigo]['clientes'] = [c['cpf'] for c in clientes]
            for cliente in clientes:
                for conta in cliente.get('contas', []):
                    destinos[(str(conta['numero']), limpar_cpf(cliente['cpf']))] = codigo
        dados['agencias'] = list(agencias.values())
        for conta in dados['contas']:
            chave = (str(conta['numero']), limpar_cpf(conta['cpf']))
            if chave in destinos:
                conta['codigo_agencia'] = destinos[chave]
