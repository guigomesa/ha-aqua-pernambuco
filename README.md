# AQUA Pernambuco para Home Assistant

Integração não oficial que lê o [Calendário Público da AQUA Pernambuco](https://gis.aquapernambuco.com.br/portal/apps/experiencebuilder/experience/?id=b373271ef6f1439ab6c3bdd184ad7964) e avisa no Home Assistant quando a sua área de abastecimento vai ficar **sem água** ou em **manutenção**.

> Não é afiliada à AQUA Pernambuco. Ela mostra o que a empresa publica no calendário. Falta de água que não foi anunciada (vazamento, quebra de adutora) não aparece aqui.

## Instalação

1. No Home Assistant, abra **Marketplace** (antigo HACS) → menu ⋮ → **Repositórios personalizados**.
2. Adicione `https://github.com/guigomesa/ha-aqua-pernambuco` com a categoria **Integração**.
3. Instale **AQUA Pernambuco** e reinicie o Home Assistant.
4. Vá em **Configurações → Dispositivos e serviços → Adicionar integração** e procure **AQUA Pernambuco**.

## Como a área é encontrada

Escolha uma das formas:

- **CDC** ou **matrícula**: os dois números estão na conta de água. É o jeito exato.
- **Localização**: o marcador começa na localização da sua casa no Home Assistant. Se o ponto estiver a menos de 100 m de outra área, a integração mostra as áreas próximas e pede para você confirmar.

Só o código da área fica guardado. CDC, matrícula e coordenadas são usados uma vez, na busca, e descartados.

## Entidades

| Entidade | O que mostra |
|---|---|
| Abastecimento (sensor) | `com_agua`, `sem_agua` ou `manutencao`. Fica *desconhecido* quando nenhum período publicado cobre o momento (o site também deixa em branco), por exemplo fora da janela de uma área com rodízio ou depois do fim do calendário. |
| Interrupção anunciada (binary sensor) | Ligado durante "Sem água" ou "Manutenção". Desligado quando nada foi anunciado para o momento. Fica *desconhecido* quando o calendário publicado acaba. |
| Início / Fim da interrupção (sensores de data) | A interrupção em curso ou a próxima. |
| Interrupções (calendário) | Cada interrupção anunciada como evento, para usar no painel e em automações. |
| Calendário publicado até (diagnóstico) | Até quando a empresa já publicou o calendário da área. |

O calendário é consultado a cada 30 minutos, e os estados mudam no minuto exato em que um período começa ou termina. Se o serviço ficar fora do ar, as entidades continuam valendo pelo calendário já baixado por até 6 horas e depois ficam indisponíveis.

No calendário, cada tipo (Sem água, Manutenção) é um evento separado. Os sensores de início e fim tratam interrupções encostadas como uma só, para o fim indicar quando a água volta.

## Exemplo de automação

Aviso assim que uma interrupção nova é anunciada (pega também as anunciadas em cima da hora):

```yaml
triggers:
  - trigger: state
    entity_id: sensor.agua_d19_inicio_da_interrupcao
    not_from: [unknown, unavailable]
    not_to: [unknown, unavailable]
actions:
  - action: notify.notify
    data:
      title: "Vai faltar água"
      message: >-
        De {{ as_timestamp(states('sensor.agua_d19_inicio_da_interrupcao')) | timestamp_custom('%d/%m %H:%M') }}
        até {{ as_timestamp(states('sensor.agua_d19_fim_da_interrupcao')) | timestamp_custom('%d/%m %H:%M') }}.
```

Troque `agua_d19` pelo prefixo das entidades da sua área.

## De onde vêm os dados

O site público é um Experience Builder do ArcGIS. A integração consulta o mesmo serviço que o site usa, sem login:

`https://gis.aquapernambuco.com.br/server/rest/services/Calendario/Aqua_Calendario_Publico/FeatureServer`

| Camada | Conteúdo |
|---|---|
| 0 `AreaAbastecimento` | Polígonos das áreas (`ID`, `NOMABAST`, `NOMECALEND`) |
| 1 `Calendario` | Períodos por área (`ID`, `Inicio`, `Termino`, `situacao`) |
| 2 `Matricula` | Matrícula → área |
| 4 `CDC` | CDC → área |

O serviço declara UTC, mas grava a hora local (o site lê com `getUTCHours`). A integração reinterpreta as datas no fuso `America/Recife`. Quando períodos se sobrepõem, vale a mesma prioridade do site: Sem água > Manutenção > Com água.

## Desenvolvimento

```bash
uv venv --python 3.14 .venv
uv pip install --python .venv/bin/python -r requirements_test.txt
.venv/bin/python -m pytest -q
```

## Licença

MIT
