# Meu Financeiro — MVP 1.0

Aplicação web responsiva para controle de cartões Visa/Mastercard, despesas, compras parceladas, gráficos por categoria e pré-visualização de faturas PDF/Excel.

## Executar com Docker

1. Instale Docker Engine e Docker Compose.
2. Na pasta do projeto, crie o arquivo de ambiente:

   ```bash
   cp .env.example .env
   ```

3. Edite `.env` e defina uma senha forte para `POSTGRES_PASSWORD`.
4. Suba os serviços:

   ```bash
   docker compose up -d --build
   ```

5. Acesse:
   - Sistema: http://localhost:5173
   - API e documentação: http://localhost:8000/docs
   - Saúde da API: http://localhost:8000/api/health

## O que já funciona

- Cadastro de cartões Visa e Mastercard, limite, fechamento e vencimento.
- Cadastro e exclusão de despesas com categoria, data e cartão.
- Compras de 1 a 48 parcelas; valor da parcela calculado na tela.
- Filtro mensal, dashboard, gráfico de distribuição por categoria e resumo por cartão.
- Leitura de arquivo PDF e Excel para pré-visualização de até 500 linhas.
- PostgreSQL persistente em volume Docker.

## Limitações importantes desta primeira versão

- Importação é somente pré-visualização: não grava lançamentos automaticamente. A estrutura das faturas varia entre emissores; o próximo passo é criar mapeadores por banco, tela de conferência e confirmação de importação para evitar duplicidades.
- O gráfico mensal soma o valor da parcela de compras cuja data de compra está no mês selecionado. A projeção de parcelas futuras e a competência real da fatura ainda precisam ser implementadas.
- Não há autenticação, criptografia de dados em repouso, backup automatizado ou integração bancária. Use inicialmente em ambiente local/privado e não exponha diretamente à internet.
- Não armazene número completo do cartão, CVV ou senha bancária. O MVP guarda apenas bandeira e últimos quatro dígitos.

## Estrutura

```text
gestao-financeira/
├── docker-compose.yml
├── .env.example
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/main.py
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── package.json
    └── src/{main.jsx,style.css}
```
