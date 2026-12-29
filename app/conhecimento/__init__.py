"""Base de conhecimento: as regras da empresa que a IA consulta.

As regras ficam na tabela `artigos`, mantida pelo painel. `busca` encontra as
que combinam com a mensagem do cliente, e é o módulo que o worker e a avaliação
chamam — a mesma busca nos dois, para a medição valer para o que roda de
verdade.
"""
