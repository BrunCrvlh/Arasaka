from datetime import datetime
from cliente import Cliente, limpar_cpf, cpf_valido
from agencia import Agencia
from abc import ABC, abstractmethod

# mexi em coisa pra carai aqui
# essas funções ajeitam o valor que vem do formulário e como ele aparece no site
def ler_valor(texto):
    # transforma 10,50 em 1050 centavos, pra não dar aquelas diferenças de float
    partes = texto.strip().replace(',', '.').split('.')
    if len(partes) > 2:
        return None
    for parte in partes:
        if not parte.isascii() or not parte.isdigit():
            return None
    centavos = 0
    if len(partes) == 2:
        if len(partes[1]) > 2:
            return None
        centavos = int(partes[1])
        if len(partes[1]) == 1:
            centavos *= 10
    return int(partes[0]) * 100 + centavos


# o valor precisa ser um número inteiro de centavos e maior que zero
def valor_valido(valor):
    return type(valor) == int and valor > 0


# aqui faz o caminho contrário: pega os centavos e mostra em reais
def brl(valor):
    sinal = ''
    if valor < 0:
        sinal = '-'
        valor = -valor
    inteiro = str(valor // 100)
    grupos = []
    while len(inteiro) > 3:
        grupos.insert(0, inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.insert(0, inteiro)
    return sinal + 'R$ ' + '.'.join(grupos) + ',' + str(valor % 100).zfill(2)


# cada depósito, saque ou transferência vira uma movimentação no extrato
class Transacao:
    def __init__(self, tipo, valor, descricao, data=None, saldo_apos=None):
        self.tipo = tipo
        self.valor = valor
        self.descricao = descricao
        self.saldo_apos = saldo_apos
        if data is None:
            data = datetime.now().strftime('%d/%m/%Y %H:%M')
        self.data = data

    # positivo entrou dinheiro e negativo saiu
    def entrada(self):
        return self.valor > 0

    def dia(self):
        for formato in ['%Y-%m-%d', '%d/%m/%Y']:
            try:
                return datetime.strptime(self.data[:10], formato).date()
            except ValueError:
                continue
        return None

    def para_dicionario(self):
        return {'tipo': self.tipo, 'valor': self.valor,
                'descricao': self.descricao, 'data': self.data,
                'saldo_apos': self.saldo_apos}


Movimentacao = Transacao  # mantém os imports das etapas anteriores


# essa é a base dos dois tipos de conta, com as operações que eles têm em comum e conta herda ABC por ser uma classe abstrata.
class Conta(ABC):
    def __init__(self, numero, cliente, agencia, login='', senha=''):
        self.numero = str(numero)
        # aqui ficam o cliente e a agência da conta, os dois já são objetos
        self.cliente = cliente
        self.agencia = agencia
        self.login = login
        self.tipo = 'conta'
        # os dois __ são pra acessar isso pelos métodos, em vez de mudar por fora
        self.__senha = senha
        self.__saldo = 0
        self.__extrato = []

    # compara com a senha dessa conta
    def autenticar(self, senha):
        return self.login != '' and self.__senha == senha

    def consultar_saldo(self):
        return self.__saldo

    def consultar_extrato(self):
        # manda uma cópia da lista, pra não apagarem o extrato com um clear sem querer
        return self.__extrato.copy()

    # monta a movimentação e coloca no extrato com o saldo daquele momento
    def registrar(self, tipo, valor, descricao):
        movimento = Transacao(tipo, valor, descricao, saldo_apos = self.__saldo)
        self.__extrato.append(movimento)

    def getSaldo(self):
        return self.consultar_saldo()

    # se o valor for válido, soma no saldo e guarda no extrato
    def depositar(self, valor):
        if not valor_valido(valor):
            return False
        self.__saldo += valor
        self.registrar('Depósito', valor, 'Depósito na conta')
        return True

    # mesma ideia do depósito, mas antes confere se tem saldo suficiente
    def sacar(self, valor):
        if not valor_valido(valor) or valor > self.__saldo:
            return False
        self.__saldo -= valor
        self.registrar('Saque', -valor, 'Saque na conta')
        return True
    
    # percorre o extrato somando separado o que entrou e o que saiu
    def totais_movimentados(self):
        entradas = 0
        saidas = 0
        for movimento in self.__extrato:
            if movimento.entrada():
                entradas += movimento.valor
            else:
                saidas -= movimento.valor
        return entradas, saidas
    
    @abstractmethod
    def descricao_tipo(self):
        return 'Conta para organizar seu dinheiro.'

    def restaurar_saldo(self, saldo):
        # usado para reconstruir saldo importado ou registrar cheque especial
        self.__saldo = saldo

    def restaurar_historico(self, saldo, movimentos):
        # isso aqui é só pra trazer de volta o que já tava salvo no json
        # não registra depósito de novo, senão ia duplicar o histórico toda vez que abrisse
        self.__saldo = saldo
        self.__extrato = movimentos.copy()

    def para_dicionario(self):
        movimentos = []
        for movimento in self.__extrato:
            movimentos.append(movimento.para_dicionario())
        dados = {'numero': self.numero, 'cpf': self.cliente.cpf,
                 'codigo_agencia': self.agencia.codigo, 'login': self.login,
                 'senha': self.__senha, 'tipo': self.tipo, 'saldo': self.__saldo,
                 'extrato': movimentos}
        if isinstance(self, ContaPoupanca):
            dados['taxaRendimento'] = self.taxaRendimento
        if isinstance(self, ContaCorrente):
            dados['limiteChequeEspecial'] = self.limiteChequeEspecial
            dados['tarifaMensal'] = self.tarifaMensal
            dados['chavesPix'] = self.chavesPix.copy()
        return dados


# os dois tipos herdam de conta e cada um muda a própria descrição
# isso é o polimorfismo daqui: chama descricao_tipo igual, mas o texto depende de objeto
class ContaCorrente(Conta):
    def __init__(self, numero, cliente, agencia, login='', senha='',
                 limiteChequeEspecial=0, tarifaMensal=0, chavesPix=None):
        # o super chama o __init__ da Conta, aí não precisa copiar tudo de novo
        super().__init__(numero, cliente, agencia, login, senha)
        self.tipo = 'corrente'
        self.limiteChequeEspecial = int(limiteChequeEspecial)
        self.tarifaMensal = int(tarifaMensal)
        self.chavesPix = [] if chavesPix is None else chavesPix.copy()

    def sacar(self, valor):
        saldo = self.consultar_saldo()
        if not valor_valido(valor) or valor > saldo + self.limiteChequeEspecial:
            return False
        if valor <= saldo:
            return super().sacar(valor)
        self.restaurar_saldo(saldo - valor)
        self.registrar('Saque', -valor, 'Saque usando cheque especial')
        return True

    def cobrarTarifaMensal(self):
        if self.tarifaMensal <= 0:
            return False
        return self.sacar(self.tarifaMensal)

    def emitirExtrato(self):
        return self.consultar_extrato()

    def cadastrarChavePix(self, chave):
        chave = chave.strip()
        if chave == '' or chave in self.chavesPix:
            return False
        self.chavesPix.append(chave)
        return True

    def descricao_tipo(self):
        return 'Sua conta para depósitos, saques e transferências do dia a dia.'

    # não deixa mandar pra própria conta nem mandar mais do que tem.
    def transferir(self, destino, valor):
            if not isinstance(destino, Conta) or destino is self:
                return False
            if not valor_valido(valor) or valor > self.consultar_saldo():
                return False
            # passou nas verificações, aí tira de uma conta e coloca na outra
            self.sacar(valor)
            destino.depositar(valor)
            return True
    
class ContaPoupanca(Conta):
    def __init__(self, numero, cliente, agencia, login='', senha='', taxaRendimento=0.005):
        super().__init__(numero, cliente, agencia, login, senha)
        self.tipo = 'poupanca'
        # no arquivo do professor, 0.005 representa 0,5% ao mês
        self.taxaRendimento = float(taxaRendimento)

    def descricao_tipo(self):
        return 'Poupança com rendimento mensal e histórico de movimentações.'

    def aplicarRendimento(self, data_referencia=None):
        if data_referencia is None:
            data_referencia = datetime.now().strftime('%Y-%m')
        else:
            data_referencia = str(data_referencia)[:7]
        for movimento in self.consultar_extrato():
            if (movimento.tipo.upper() == 'RENDIMENTO' and
                    str(movimento.data)[:7] == data_referencia):
                return 0
        saldo = self.consultar_saldo()
        if saldo <= 0 or self.taxaRendimento <= 0:
            return 0
        rendimento = int(saldo * self.taxaRendimento + 0.5)
        if rendimento > 0:
            data = datetime.now().strftime('%Y-%m-%d')
            movimentos = self.consultar_extrato()
            movimentos.append(Transacao(
                'RENDIMENTO', rendimento, 'Rendimento mensal da poupança',
                data, saldo + rendimento))
            self.restaurar_historico(saldo + rendimento, movimentos)
        return rendimento

    def completarRendimentosHistoricos(self):
        # completa os meses sem rendimento, sem recalcular os valores que vieram no arquivo
        movimentos_por_mes = {}
        for movimento in self.consultar_extrato():
            try:
                data = datetime.strptime(str(movimento.data)[:10], '%Y-%m-%d')
            except (TypeError, ValueError):
                continue
            mes = data.strftime('%Y-%m')
            if mes not in movimentos_por_mes:
                movimentos_por_mes[mes] = []
            movimentos_por_mes[mes].append(movimento)

        if len(movimentos_por_mes) == 0:
            return 0

        primeiro_mes = min(movimentos_por_mes)
        ultimo_mes = max(movimentos_por_mes)
        ano, mes = int(primeiro_mes[:4]), int(primeiro_mes[5:7])
        saldo = 0
        novo_extrato = []
        quantidade_rendimentos = 0

        while ano * 100 + mes <= int(ultimo_mes[:4]) * 100 + int(ultimo_mes[5:7]):
            chave_mes = str(ano) + '-' + str(mes).zfill(2)
            movimentos = movimentos_por_mes.get(chave_mes, [])
            movimentos.sort(key=lambda item: item.data)
            tem_rendimento = False

            for movimento in movimentos:
                saldo += movimento.valor
                movimento.saldo_apos = saldo
                novo_extrato.append(movimento)
                if movimento.tipo.upper() == 'RENDIMENTO':
                    tem_rendimento = True

            if not tem_rendimento and saldo > 0 and self.taxaRendimento > 0:
                rendimento = int(saldo * self.taxaRendimento + 0.5)
                if rendimento > 0:
                    saldo += rendimento
                    ultimo_dia = 31
                    if mes in [4, 6, 9, 11]:
                        ultimo_dia = 30
                    elif mes == 2:
                        ultimo_dia = 29 if ano % 4 == 0 and (ano % 100 != 0 or ano % 400 == 0) else 28
                    data_rendimento = chave_mes + '-' + str(ultimo_dia).zfill(2)
                    novo_extrato.append(Transacao(
                        'RENDIMENTO', rendimento, 'Rendimento mensal da poupança',
                        data_rendimento, saldo))
                    quantidade_rendimentos += 1

            mes += 1
            if mes > 12:
                mes = 1
                ano += 1

        self.restaurar_historico(saldo, novo_extrato)
        return quantidade_rendimentos

    def consultarProjecaoRendimento(self, meses):
        if type(meses) != int or meses < 0:
            return None
        saldo = self.consultar_saldo()
        for mes in range(meses):
            saldo = int(saldo * (1 + self.taxaRendimento) + 0.5)
        return saldo

    def rendimento_total(self):
        total = 0
        for movimento in self.consultar_extrato():
            if movimento.tipo.upper() == 'RENDIMENTO':
                total += movimento.valor
        return total

    def resgateTotal(self):
        saldo = self.consultar_saldo()
        if saldo <= 0:
            return False
        return self.sacar(saldo)

    # nomes em snake_case para o resto do site continuar simples
    def aplicar_rendimento(self):
        return self.aplicarRendimento()

    def completar_rendimentos_historicos(self):
        return self.completarRendimentosHistoricos()

    def consultar_projecao_rendimento(self, meses):
        return self.consultarProjecaoRendimento(meses)

    def resgatar_total(self):
        return self.resgateTotal()

class ResumoAgencia:
    def __init__(self, agencia, quantidade, total):
        self.agencia = agencia
        self.quantidade = quantidade
        self.total = total


# o banco junta os clientes, agências e contas pra não ficar tudo solto no app
class Banco:
    def __init__(self, nome):
        self.nome = nome
        self.__clientes = []
        self.__agencias = []
        self.__contas = []
        self.proximo_numero = 1

    def listar_clientes(self):
        return self.__clientes.copy()

    def listar_agencias(self):
        return self.__agencias.copy()

    # sem cpf mostra todas, com cpf deixa só as contas daquele cliente
    def listar_contas(self, cpf=''):
        if cpf == '':
            return self.__contas.copy()
        cpf = limpar_cpf(cpf)
        return [conta for conta in self.__contas if conta.cliente.cpf == cpf]

    def buscar_cliente(self, cpf):
        cpf = limpar_cpf(cpf)
        for cliente in self.__clientes:
            if cliente.cpf == cpf:
                return cliente
        return None

    def buscar_agencia(self, codigo):
        for agencia in self.__agencias:
            if str(agencia.codigo) == str(codigo):
                return agencia
        return None

    # procura a conta pelo número e devolve None se não achar
    def buscar_conta(self, numero):
        for conta in self.__contas:
            if str(conta.numero) == str(numero):
                return conta
        return None

    def apagar_conta(self, numero):
        conta = self.buscar_conta(numero)
        if conta is None or conta.consultar_saldo() != 0:
            return False
        conta.cliente.removerConta(numero)
        self.__contas.remove(conta)
        return True

    def buscar_login(self, login):
        for conta in self.__contas:
            if conta.login == login:
                return conta
        return None

    def cadastrar_cliente(self, nome, cpf, telefone='', email=''):
        nome = nome.strip()
        cpf = limpar_cpf(cpf)
        if nome == '' or not cpf_valido(cpf) or self.buscar_cliente(cpf) is not None:
            return None
        cliente = Cliente(nome, cpf, telefone, email)
        self.__clientes.append(cliente)
        return cliente

    def restaurar_cliente(self, dados):
        # aqui os dados já vieram do arquivo local, não é um cadastro pelo formulário caso pareça
        cpf = limpar_cpf(dados['CPF'])
        cliente = self.buscar_cliente(cpf)
        if cliente is None:
            cliente = Cliente(dados['Nome'], cpf, dados.get('telefone', ''),
                              dados.get('email', ''))
            self.__clientes.append(cliente)
        return cliente

    def cadastrar_agencia(self, codigo, nome, cidade):
        codigo, nome, cidade = codigo.strip(), nome.strip(), cidade.strip()
        if codigo == '' or nome == '' or cidade == '':
            return None
        for agencia in self.__agencias:
            if agencia.codigo == codigo:
                return None
        agencia = Agencia(codigo, nome, cidade)
        self.__agencias.append(agencia)
        return agencia

    def abrir_conta(self, nome, cpf, codigo, login, senha, tipo):
        # confere tudo primeiro, pra não cadastrar metade das coisas e dar erro depois
        nome, cpf, login = nome.strip(), limpar_cpf(cpf), login.strip()
        if nome == '' or not cpf_valido(cpf):
            return None, 'Informe o nome e um CPF válido.'
        agencia = self.buscar_agencia(codigo)
        if agencia is None:
            return None, 'Escolha uma agência disponível.'
        if login == '' or senha.strip() == '':
            return None, 'Preencha o login e a senha.'
        if self.buscar_login(login) is not None:
            return None, 'Este login já está em uso. Escolha outro.'
        if tipo not in ['corrente', 'poupanca']:
            return None, 'Escolha um tipo de conta válido.'
        cliente = self.buscar_cliente(cpf)
        if cliente is None:
            cliente = self.cadastrar_cliente(nome, cpf)
        if tipo in ['corrente', 'ContaCorrente']:
            conta = ContaCorrente(self.proximo_numero, cliente, agencia, login, senha)
        else:
            conta = ContaPoupanca(self.proximo_numero, cliente, agencia, login, senha)
        self.__contas.append(conta)
        cliente.adicionarConta(conta)
        agencia.adicionarCliente(cliente)
        self.proximo_numero += 1
        return conta, 'Conta aberta com sucesso.'

    def importar_dados_bancarios(self, dados, arquivo_local=False):
        maior_numero = 0
        for dados_agencia in dados:
            codigo = str(dados_agencia['numero'])
            agencia = self.cadastrar_agencia(codigo, dados_agencia['nome'], dados_agencia['endereco'])
            if agencia is None:
                raise ValueError('Agência inválida ou repetida: ' + codigo)
            for dados_cliente in dados_agencia.get('clientes', []):
                cpf = limpar_cpf(dados_cliente.get('cpf', ''))
                cliente = self.buscar_cliente(cpf)
                if cliente is None:
                    cliente = Cliente(dados_cliente.get('nome', ''), cpf,
                                      dados_cliente.get('telefone', ''),
                                      dados_cliente.get('email', ''))
                    self.__clientes.append(cliente)
                agencia.adicionarCliente(cliente)

                for dados_conta in dados_cliente.get('contas', []):
                    numero = str(dados_conta['numero'])
                    login = dados_conta.get('login', '')
                    senha = dados_conta.get('senha', '')
                    if dados_conta.get('tipo') == 'ContaPoupanca':
                        conta = ContaPoupanca(numero, cliente, agencia, login, senha,
                                              dados_conta.get('taxaRendimento', 0.005))
                    elif dados_conta.get('tipo') == 'ContaCorrente':
                        conta = ContaCorrente(numero, cliente, agencia, login, senha,
                            round(dados_conta.get('limiteChequeEspecial', 0) * 100),
                            round(dados_conta.get('tarifaMensal', 0) * 100),
                            dados_conta.get('chavesPix', []))
                    else:
                        continue

                    movimentos = []
                    saldo_calculado = 0
                    for transacao in dados_conta.get('transacoes', []):
                        valor = round(float(transacao.get('valor', 0)) * 100)
                        tipo_mov = transacao.get('tipo', 'MOVIMENTAÇÃO')
                        if not arquivo_local and tipo_mov in ['SAQUE', 'PIX_ENVIADO', 'PAGAMENTO']:
                            valor = -valor
                        saldo_calculado += valor
                        saldo_apos = saldo_calculado
                        if arquivo_local:
                            saldo_apos = transacao.get('saldo_apos')
                            if saldo_apos is not None:
                                saldo_apos = round(saldo_apos * 100)
                        descricao = transacao.get('descricao', tipo_mov.replace('_', ' ').capitalize())
                        movimentos.append(Transacao(tipo_mov, valor, descricao,
                                                    transacao.get('data'), saldo_apos))
                    saldo = round(float(dados_conta.get('saldo', 0)) * 100)
                    conta.restaurar_historico(saldo, movimentos)
                    self.__contas.append(conta)
                    cliente.adicionarConta(conta)
                    if conta.numero.isdigit() and int(conta.numero) > maior_numero:
                        maior_numero = int(conta.numero)

        self.proximo_numero = maior_numero + 1
        return self

    def autenticar(self, login, senha):
        conta = self.buscar_login(login.strip())
        if conta is not None and conta.autenticar(senha):
            return conta
        return None

    def transferir(self, numero_origem, numero_destino, valor):
        origem = self.buscar_conta(numero_origem)
        destino = self.buscar_conta(numero_destino)
        if origem is None or destino is None:
            return False
        if not isinstance(origem, ContaCorrente):
            return False
        return origem.transferir(destino, valor)

    # percorre as contas e soma os saldos
    def montante_total(self):
        total = 0
        for conta in self.__contas:
            total += conta.consultar_saldo()
        return total

    # pra cada agência, conta quantas contas ela tem e soma o dinheiro delas
    def resumo_agencias(self):
        resumo = []
        for agencia in self.__agencias:
            quantidade = 0
            total = 0
            for conta in self.__contas:
                if conta.agencia is agencia:
                    quantidade += 1
                    total += conta.consultar_saldo()
            resumo.append(ResumoAgencia(agencia, quantidade, total))
        return resumo

    def restaurar_conta(self, dados):
        # pega os dados do json e monta a conta de novo como objeto
        cliente = self.buscar_cliente(dados['cpf'])
        agencia = self.buscar_agencia(dados['codigo_agencia'])
        if (cliente is None or agencia is None or
                self.buscar_conta(dados['numero']) is not None):
            return None
        tipo = dados['tipo']
        if tipo in ['poupanca', 'ContaPoupanca']:
            conta = ContaPoupanca(dados['numero'], cliente, agencia,
                dados.get('login', ''), dados.get('senha', ''),
                dados.get('taxaRendimento', 0.005))
        elif tipo in ['corrente', 'ContaCorrente']:
            conta = ContaCorrente(dados['numero'], cliente, agencia,
                dados.get('login', ''), dados.get('senha', ''),
                dados.get('limiteChequeEspecial', 0),
                dados.get('tarifaMensal', 0), dados.get('chavesPix', []))
        else:
            return None
        self.__contas.append(conta)
        cliente.adicionarConta(conta)
        agencia.adicionarCliente(cliente)
        if conta.numero.isdigit() and int(conta.numero) >= self.proximo_numero:
            self.proximo_numero = int(conta.numero) + 1
        return conta
