# Coletor de Tarifário de Atrações

Entra nos sites das atrações, consulta os preços para algumas datas de visita e publica um painel comparativo.

**Quando roda:** automaticamente nos dias 1 e 15 e no último dia de cada mês, às 07h (Brasília). Também dá para rodar quando quiser em **Actions → Coletar tarifário → Run workflow**.

## Como colocar no ar (uma vez só)

1. Crie um repositório no GitHub e suba todos estes arquivos, incluindo a pasta `.github`.
2. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**.
3. Em **Settings → Pages**, escolha **Deploy from a branch**, branch `main` e pasta `/docs`.
4. Edite o `sites.yaml` com as atrações (veja abaixo).
5. Vá em **Actions → Coletar tarifário → Run workflow** para fazer a primeira coleta.
6. O painel fica em `https://<seu-usuario>.github.io/<nome-do-repo>/`.

> Se o repositório for privado, o GitHub Pages exige um plano pago (Team ou Enterprise).

## Situação das atrações (testado em 01/12/2026)

| Atração | Status |
|---|---|
| Parque do Caracol, Pé da Cascata | ✅ funcionando (preço não depende da data) |
| Snowland, Acquamotion, Skyglass, Space Adventure, Olivas, Mini Mundo, Mundo a Vapor, NBA Park, Florybal | ✅ funcionando com data de visita |
| Alpen Park, Bondinhos Aéreos | ⚠️ não abriram no ambiente de testes; configurados mas não testados |
| Le Jardin (Lavandas) | ❌ bloqueia robôs (verificação Cloudflare) |

O Acquamotion às vezes também mostra a verificação anti-robô. Quando isso acontecer, ele aparece em "Problemas" naquela coleta.

Para testar uma atração sem gravar nada: `python coletor.py snowland` (use parte do nome).

## Configurando as atrações (`sites.yaml`)

- **`datas_visita`** define quais datas de visita são consultadas em cada coleta. O padrão é a próxima quarta, o próximo sábado e daqui a 30 dias. Assim a comparação é sempre equivalente, por exemplo "sábado" contra "sábado".
- **Data na URL (preferível):** abra o site, escolha uma data e veja se ela aparece no endereço. Se aparecer, troque a data por `{data}`. Exemplo: `...?date={data}`. Ajuste `formato_data` se o site usar outro formato, como `%d/%m/%Y`.
- **Data por clique:** quando a data não aparece na URL, use `clicar` com os seletores do calendário. Exemplo: `"[data-date='{data}']"`.
- **Seletores (`item`, `tipo`, `preco`)** são opcionais. Sem eles, o coletor captura todos os valores em "R$" da página, o que funciona, mas pode trazer valores extras.

## Onde ficam os dados

- `dados/historico.csv` guarda todas as coletas. Abre direto no Excel.
- `docs/dados.json` tem o mesmo conteúdo e é lido pelo painel.
- O painel tem uma seção **"Problemas na última coleta"**. Se um site mudar de layout ou bloquear o acesso, ele aparece ali.

## Observações

- O GitHub pode atrasar execuções agendadas em alguns minutos ou horas em horários de pico.
- O robô navega como um visitante comum (abre a página, escolhe a data, lê o preço) e não burla verificações anti-robô. Respeite os termos de uso de cada site. A coleta é leve: poucas páginas, 3 vezes por mês.
- Se um site mudar de layout, a atração aparece em "Problemas" e os seletores no `sites.yaml` precisam ser ajustados.
