from statsmodels.regression.linear_model import OLS


class Relatorio:
    def __init__(self, conta):
        self.conta = conta

    def gerar(self):
        patrimonio = []
        for conta in self.conta.cliente.getContas():
            if conta.consultar_saldo() > 0:
                patrimonio.append({'conta': conta.numero, 'saldo': conta.consultar_saldo() / 100})

        meses = {}
        por_dia = {}
        for transacao in self.conta.consultar_extrato():
            dia = transacao.dia()
            if dia is None:
                continue
            mes = dia.strftime('%Y-%m')
            if mes not in meses:
                meses[mes] = [0, 0]
            if transacao.entrada():
                meses[mes][0] += transacao.valor
            else:
                meses[mes][1] -= transacao.valor
            por_dia[dia] = por_dia.get(dia, 0) + transacao.valor

        # O arquivo pode começar com dinheiro na conta antes da primeira transação.
        saldo = self.conta.consultar_saldo() - sum(por_dia.values())
        dias = sorted(por_dia)
        saldos = []
        for dia in dias:
            saldo += por_dia[dia]
            saldos.append(saldo / 100)

        tendencia = []
        inclinacao = None
        if len(dias) >= 2:
            # Cada linha tem o termo constante e os dias desde o primeiro movimento.
            x = [[1, (dia - dias[0]).days] for dia in dias]
            modelo = OLS(saldos, x).fit()
            tendencia = modelo.predict(x).tolist()
            inclinacao = round(float(modelo.params[1]), 2)

        return {'patrimonio': patrimonio, 'meses': sorted(meses),
                'entradas': [meses[m][0] / 100 for m in sorted(meses)],
                'saidas': [meses[m][1] / 100 for m in sorted(meses)],
                'dias': [dia.isoformat() for dia in dias], 'saldos': saldos,
                'tendencia': tendencia, 'inclinacao': inclinacao}
