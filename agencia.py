# criando a classe agencia
class Agencia:
    def __init__(self, numero, nome, endereco):
        self.numero = str(numero)
        self.codigo = self.numero
        self.nome = nome
        self.endereco = endereco
        self.cidade = endereco
        self.clientes = []

# recebe um objeto cliente e o coloca na lista se ele ainda não estiver nela
    def adicionarCliente(self, cliente):
        if cliente not in self.clientes:
            self.clientes.append(cliente)
            
# percorre a lista e verifica se ja existe um cliente com aquele cpf ai ele retorna True se encontrar e False se nao, apesar do nome 
# esse metodo nao adiciona o cliente; ele so verifica
    def adicionarClienteCpf(self, cpf):
        for cliente in self.clientes:
            if cliente.cpf == cpf:
                return True
        return False

# devolve uma cópia da lista de clientes
    def getClientes(self):
        return self.clientes.copy()
# junta o codigo e o nome para montar um texto para o site
    def identificacao(self):
        return self.codigo + ' · ' + self.nome

# transforma os dados da agencia em um dicionario, que pode se transformad e salvo no JSON
    def para_dicionario(self):
        return {'Codigo da agencia': self.codigo,
                'Nome da agencia': self.nome, 'Cidade': self.cidade,
                'clientes': [cliente.cpf for cliente in self.clientes]}

