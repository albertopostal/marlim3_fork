"""The films in Portuguese: what script.py says in English, with the same names. script.py reads it when DEMO_LANG is pt.

WORDED: the words under the picture, by their English text in scenes.py. SOUNDS: how to say what is written another way."""

VOICE_NAME = "pf_dora"
VOICE_LANG = "pt-br"
SPEED = 1.0
NAMES = {"long": "pt-10min", "short": "pt-1min"}
SECONDS = {"long": 600.0, "short": 59.5}
SUBTITLES = "por"
SOUNDS = {"UI": "U I", "pigs": "píguis", "pig": "pígui", "riser": "ráizer", "flowline": "flôu láin", "gas-lift": "gás lift",
          "FLOWedit": "flôu édit", "Linux": "línucs", "pT": "pê tê"}

VOICE = {
    "title": "Conheça o Marlim 3 UI, a interface gráfica do simulador de escoamento multifásico Marlim 3. "
             "Nesta visita à primeira versão, vamos montar um modelo, simular, ler os resultados e estudar o que vem depois.",
    "start": "A página inicial deixa os modelos recentes, os demos e o motor a um clique.",
    "new1": "E você nunca começa de um arquivo em branco. Novo modelo escreve um poço produtor, uma linha com seu riser, "
            "ou uma rede de coleta inteira, a partir de poucos números.",
    "new2": "Os valores iniciais são os usuais. Digite os seus na unidade que tiver, e eles são convertidos.",
    "new3": "O modelo abre completo, pronto para o regime permanente.",
    "new4": "Um clique, e o poço inteiro tem resultados.",

    "open": "Agora, algo maior: um poço submarino com bomba, gas-lift, flowline, riser, e uma parada longa.",
    "flow1": "Clique em um equipamento no desenho, e a árvore, o editor e a ajuda vão direto a ele.",
    "flow2": "Os valores são editados no lugar, com a unidade ao lado, e toda alteração pode ser desfeita.",
    "time": "A linha do tempo mostra tudo o que muda durante a simulação: válvulas, chokes, bombas, "
            "e até o lançamento de um pig.",
    "equip1": "Para adicionar um equipamento, preencha um formulário. São quatorze tipos, do reservatório ao pig.",
    "equip2": "A bomba pede a posição, e diz em qual duto ela fica. "
              "Depois vêm os valores no tempo, e a curva. Adicione, e ela aparece no desenho.",
    "views1": "O mesmo modelo tem várias visões. Permanente é um formulário curto, só com o que o regime permanente usa.",
    "views2": "Os dutos são uma tabela, ao lado do desenho da linha.",
    "views3": "Seções transversais desenha as camadas em escala, e calcula a troca de calor.",
    "views4": "Fluidos mostra onde cada um é usado. Transientes desenha tudo o que varia no tempo. "
              "E Saída escolhe o que o motor vai gravar.",
    "views5": "O resumo reúne comprimentos, volumes e equipamentos. "
              "E o texto do modelo está sempre à mão, com busca, dobras e ajuda.",
    "walls1": "Veja esta seção de perto. São treze camadas, cada uma com seu material e sua espessura, "
              "e a troca de calor da parede inteira aparece ao lado.",
    "cells1": "Nas tabelas, um valor copiado vai para todas as células selecionadas, de uma só vez.",
    "cells2": "E um clique com o botão direito traz as temperaturas de um perfil da biblioteca para os dutos escolhidos.",
    "out1": "Antes de uma simulação longa, decida o que guardar. Os perfis podem ficar próximos durante a parada, "
            "e espaçados quando pouco acontece.",
    "out2": "Para as tendências, escolha os pontos e as variáveis, ou distribua os pontos ao longo da linha.",
    "text1": "No texto, busque qualquer palavra, recolha o que não interessa, "
             "e pare o ponteiro sobre uma chave para ler o que ela significa.",
    "errors1": "Os erros aparecem antes de simular. Este duto aponta para uma seção que não existe, "
               "e o problema entra na lista na mesma hora.",
    "errors2": "Basta desfazer, e o problema some.",

    "run1": "Vamos deixar o óleo um pouco mais leve, e simular. Antes, é preciso salvar o modelo. "
            "Marque esta opção, e daqui em diante ele é salvo sem perguntar.",
    "run2": "O motor parte direto do modelo aberto, e os resultados abrem enquanto ele ainda trabalha.",
    "run3": "As tendências crescem com a simulação, e a linha do tempo mostra até onde ela chegou.",
    "charts1": "Os gráficos são feitos para olhar de perto. Segure control para juntar variáveis, cada uma em seu eixo.",
    "charts2": "Gire a roda para ampliar a repartida, e acompanhe os valores sob o ponteiro. "
               "Depois, copie a imagem, ou os números, direto para o seu relatório.",
    "charts3": "E o resumo permanente reúne todas as vazões e pressões do início em uma só tabela.",
    "prof": "No fim, os perfis mostram a linha inteira em qualquer instante. Arraste o cursor, e a curva acompanha.",
    "prof2": "O tempo pode ser lido em segundos, minutos, horas ou dias, e a escolha vale para todos os resultados.",
    "pattern1": "O arranjo de fases é uma das variáveis. Uma legenda diz o que cada número significa, "
                "das bolhas às golfadas, e qual critério foi usado.",
    "meas1": "Tem dados de campo? Cole a tabela da planilha. "
             "Cada coluna encontra sua variável, sua unidade e seu lugar na linha.",
    "meas2": "Os pontos aparecem sobre a simulação, e a tabela abaixo diz qual é a diferença, "
             "na média e no pior caso.",
    "calc1": "Algumas variáveis são calculadas pela interface. Para o subresfriamento de hidrato, "
             "escolha uma curva da biblioteca, e a variável na lista.",
    "calc2": "Acima de zero, pode haver hidrato. A linha esfria durante a parada, "
             "e quando a pressão volta a subir, parte dela passa desse limite.",
    "calc3": "Outras já vêm prontas, como a razão de velocidade erosional e a margem para parafina. "
             "E você pode escrever as suas. Aqui, o fluxo mássico do líquido é a massa específica vezes a velocidade superficial.",
    "calc4": "A expressão é conferida enquanto você digita, e o resultado é desenhado como qualquer outra variável.",
    "pt": "A mesma curva de hidrato pode ser vista sobre a pressão e a temperatura da linha inteira.",
    "cool1": "Então, quanto tempo este poço pode ficar parado? A visão Resfriamento responde. Escolha a válvula que marca o início. "
             "A conta termina quando o primeiro trecho entra no envelope de hidratos: aqui, quase cinco horas depois.",
    "cool2": "O mapa tem o comprimento na horizontal, e o tempo subindo. As cores dizem onde ainda está quente, "
             "e onde pode haver hidrato.",
    "cool3": "Peça uma margem de segurança, e a resposta muda.",

    "geo1": "A visão 3D constrói a linha a partir dos dutos do modelo, com o poço, o anular, a flowline e o riser.",
    "geo2": "Você escolhe o que aparece em volta: a unidade de produção, a água, a formação. "
            "E a rocha vem das propriedades do modelo, ou da sua escolha.",
    "kit1": "Agora, até a válvula de gas-lift. As setas são o gás descendo pelo anular. "
            "A válvula está aberta, e o gás borbulha na coluna.",
    "kit2": "Passe do início da parada, e tudo muda. A válvula fecha, a bomba desliga, e o gás fica parado. "
            "A lista diz o que cada equipamento está fazendo.",
    "pig1": "Mais tarde, um pig é lançado. A posição dele é estimada pelas velocidades gravadas, "
            "e você pode acompanhá-lo pela linha.",
    "pig2": "Ele sobe o riser, e chega ao recebedor na plataforma.",

    "cont1": "E se for preciso ver mais adiante? Não é preciso simular tudo de novo. "
             "Continuar de um estado salvo escreve um modelo que segue dali, pelo tempo que você pedir.",
    "cont2": "O primeiro modelo fica como estava, e a nova simulação aparece no relógio da simulação inteira.",

    "vfp1": "Para estudos maiores, digite um intervalo, e a série inteira é preenchida.",
    "vfp2": "O motor roda todas as combinações, e os resultados voltam como uma família de curvas.",
    "gen1": "O gerador de casos escreve muitos modelos a partir de um. Escolha uma propriedade, dê alguns valores, "
            "e cada um vira um caso.",
    "batch": "Eles vão direto para o lote. A página Simulação roda todos, "
             "e transforma o log do motor em um relatório fácil de ler.",
    "compare": "Depois, múltiplos resultados junta os casos: "
               "o mesmo poço com três pressões de separador, no mesmo gráfico.",
    "diff": "Comparar modelos lista as diferenças entre dois deles e, logo abaixo, o que elas fizeram com os resultados.",

    "net1": "Um poço raramente trabalha sozinho. Uma rede de coleta também nasce de poucos números, e abre como um diagrama: "
            "um cartão para cada tramo, e setas no sentido do escoamento.",
    "net2": "Arraste da ponta de um tramo para ligá-lo a outro. "
            "Voltas, arquivos ausentes e pontas que não se encontram são apontados na hora.",
    "net3": "Depois da simulação, cada cartão mostra suas vazões e pressões, e a linha acima diz se a rede convergiu.",
    "net4": "E um duplo clique abre qualquer tramo, como um modelo próprio.",

    "lib": "A biblioteca guarda seus perfis de temperatura, de velocidade e de hidrato.",
    "lib2": "Aplique um deles a toda a linha, só ao poço, ou só ao trecho submarino, em um modelo ou em vários.",
    "tools": "E se os seus modelos estão no Marlim 2 ou no FLOWedit, os conversores trazem para cá.",
    "units1": "Prefere unidades de campo? Escolha uma vez, e todas as tabelas e gráficos acompanham. "
              "Os arquivos continuam nas unidades do motor.",
    "prefs": "Escolha também as cores dos gráficos: "
             "fáceis de distinguir, fortes para apresentações, ou as da empresa.",
    "look1": "Todo comando está a poucas teclas. Trabalhe no claro, no escuro ou em alto contraste,",
    "look2": "em português ou em inglês, com troca imediata.",
    "end": "Marlim 3 UI, para Windows e Linux. Feito para prototipagem e uso acadêmico. Obrigada por assistir.",

    "s-title": "Marlim 3 UI: simulação de escoamento multifásico, no seu computador.",
    "s-new": "Monte um poço, uma linha ou uma rede a partir de poucos números.",
    "s-open": "Clique em um equipamento, e edite seus valores.",
    "s-errors": "Os erros aparecem antes de simular.",
    "s-run": "Simule com um clique, e veja os resultados crescerem.",
    "s-prof": "Arraste o tempo, e a linha inteira acompanha.",
    "s-meas": "Compare com seus dados de campo.",
    "s-calc": "Calcule o subresfriamento de hidrato, ou a variável que você quiser.",
    "s-cool": "Descubra quanto tempo a parada pode durar antes que haja risco de hidrato.",
    "s-geo": "Explore o poço, a linha e o riser em 3D, e siga o pig até a plataforma.",
    "s-batch": "Rode muitos casos de uma vez, e compare as curvas.",
    "s-net": "Ligue os poços em uma rede.",
    "s-look": "Com as suas unidades, as suas cores, em português ou em inglês.",
    "s-end": "Marlim 3 UI, para Windows e Linux.",
}

CHAPTERS = {
    "Marlim 3 UI": "Marlim 3 UI", "A well from a few numbers": "Um poço a partir de poucos números", "The model": "O modelo",
    "Running it": "A simulação", "Results": "Resultados", "3D": "3D", "Studies": "Estudos", "Networks": "Redes",
    "Library, converters and preferences": "Biblioteca, conversores e preferências",
}

SHORT = [
    ("s-title", "Marlim 3 UI", "", [("title", None, 0, 4)]),
    ("s-new", "Novo modelo", "Um poço, uma linha ou uma rede completos", [("start", "form", 0, 3.6), ("newrun", "created", 0, 1.3)]),
    ("s-open", "Modelo", "Clique em um equipamento da linha e edite", [("flow", "click", 0, 4.2)]),
    ("s-errors", "Problemas", "Uma referência errada aparece antes de simular", [("errors", "typed", 0, 2.8)]),
    ("s-run", "Simulação", "Resultados ao vivo enquanto o motor trabalha", [("run", "running", 0, 1.05), ("quick", None, 0, 3.4)]),
    ("s-prof", "Perfis", "A linha inteira em qualquer instante", [("profiles", "drag", 0, 4)]),
    ("s-meas", "Dados medidos", "Dados de campo sobre a simulação, com os erros  ·  dados ilustrativos", [("measured", "drawn", 0, 3)]),
    ("s-calc", "Variáveis calculadas", "Subresfriamento de hidrato, ou as suas próprias expressões",
     [("calculated", "subcooling", 0, 3), ("calculated", "own", 0, 1.8)]),
    ("s-cool", "Resfriamento", "Do fechamento do poço ao envelope de hidratos", [("cooldown", "map", 0, 5.5)]),
    ("s-geo", "3D", "A geometria do modelo, e a posição estimada do pig", [("geometry", "orbit", 0, 4.6), ("pig", "riser", 0, 4)]),
    ("s-batch", "Gerar, rodar e comparar", "Muitos modelos a partir de um, no mesmo gráfico",
     [("generate", "typed", 0, 1.4), ("batch", "ran", 0, 1.2), ("compare", "chart", -.5, 2)]),
    ("s-net", "Redes", "Poços e linhas juntos, com os resultados de cada tramo", [("branches", "ran", 0, 3)]),
    ("s-look", "Do seu jeito", "Unidades, paletas, temas, português e inglês",
     [("prefs", "palettes", 0, 2), ("look", "light", 0, 1.4), ("look", "language", 0, 1.6)]),
    ("s-end", "", "", [("end", None, 0, 4)]),
]

CARDS = {
    "title": ["Marlim 3 UI", "Monte, simule e analise modelos de escoamento multifásico no seu computador"],
    "end": ["Marlim 3 UI", "Windows e Linux  ·  Português e inglês  ·  Python e Qt",
            "github.com/albertopostal/marlim3_fork   ›   tools/marlim3_ui",
            "Somente para prototipagem e fins acadêmicos. Não validado para decisões de engenharia."],
}

WORDED = {
    "time-lapse": "acelerado",
    "Live results": "Resultados ao vivo",
    "Trends grow while the engine is still running": "As tendências crescem enquanto o motor ainda trabalha",
    "Start page": "Página inicial",
    "Recent models, ready-made demos and the engine, one click away":
        "Modelos recentes, demos prontos e o motor, a um clique",
    "New model": "Novo modelo",
    "A well, a flowline and riser, or a gathering network, from a few numbers":
        "Um poço, uma linha com riser ou uma rede de coleta, a partir de poucos números",
    "Type in the units you have: they are converted": "Digite nas unidades que tiver: elas são convertidas",
    "Complete, and ready for a steady-state run": "Completo e pronto para o regime permanente",
    "Model": "Modelo",
    "A subsea well with a pump, gas lift, a flowline, a riser and a long shutdown":
        "Um poço submarino com bomba, gas-lift, flowline, riser e uma parada longa",
    "Branch": "Tramo",
    "Click equipment on the line: the tree, the editor and the help follow":
        "Clique em um equipamento da linha: a árvore, o editor e a ajuda acompanham",
    "Editing": "Edição",
    "Units beside names, help from the schema, and undo for every change":
        "Unidade ao lado do nome, ajuda para cada chave e desfazer para toda alteração",
    "Timeline": "Linha do tempo",
    "Every change over simulated time, and the time the run has reached":
        "Tudo o que muda no tempo simulado, e até onde a simulação chegou",
    "Add equipment": "Adicionar equipamento",
    "A form for each of fourteen kinds": "Um formulário para cada um dos quatorze tipos",
    "Position, values over time and, for a pump, its curve": "Posição, valores no tempo e, na bomba, a curva",
    "Steady state": "Permanente",
    "A short form: what a steady-state run uses": "Um formulário curto: o que o regime permanente usa",
    "Ducts": "Dutos",
    "The whole line as a table, beside its drawing": "A linha inteira em uma tabela, ao lado do desenho",
    "Cross-sections": "Seções transversais",
    "Layers drawn to scale, with their heat transfer": "Camadas em escala, com a troca de calor",
    "Fluids": "Fluidos",
    "Every fluid, its options and where it is used": "Cada fluido, suas opções e onde é usado",
    "Transients": "Transientes",
    "Every input that changes over time, one chart per unit": "Toda entrada que varia no tempo, um gráfico por unidade",
    "Output": "Saída",
    "Profile instants, trend points and variables": "Instantes dos perfis, pontos das tendências e variáveis",
    "Summary": "Resumo",
    "Lengths, volumes and equipment by position": "Comprimentos, volumes e equipamentos por posição",
    "Text": "Texto",
    "The JSON itself, with folding, search and help": "O próprio JSON, com dobras, busca e ajuda",
    "Every layer to scale, with its material, thickness and heat transfer":
        "Cada camada em escala, com material, espessura e troca de calor",
    "Tables": "Tabelas",
    "One value copied goes into every cell selected": "Um valor copiado vai para todas as células selecionadas",
    "A right click brings the temperatures of a profile of the library":
        "O botão direito traz as temperaturas de um perfil da biblioteca",
    "The instants of the profiles, and the points and variables of the trends":
        "Os instantes dos perfis, e os pontos e variáveis das tendências",
    "Find, replace, folding and the meaning of each key": "Localizar, substituir, dobras e o significado de cada chave",
    "Problems": "Problemas",
    "A wrong reference is caught before you run": "Uma referência errada aparece antes de simular",
    "Undo, and the error is gone": "Desfaça, e o erro some",
    "Run": "Simulação",
    "Edit, run, and let it save for you": "Edite, simule e deixe que ele salve por você",
    "One click starts the engine, straight from the open model": "Um clique inicia o motor, direto do modelo aberto",
    "Measured data": "Dados medidos",
    "Paste a table from a spreadsheet, or open a CSV file  ·  illustrative data":
        "Cole a tabela de uma planilha, ou abra um arquivo CSV  ·  dados ilustrativos",
    "Drawn over the run, with the errors of each case  ·  illustrative data":
        "Sobre a simulação, com os erros de cada caso  ·  dados ilustrativos",
    "Trends": "Tendências",
    "Several variables on one chart, each on its own axis": "Várias variáveis em um gráfico, cada uma em seu eixo",
    "Zoom with the wheel, follow the values, copy the picture or the data":
        "Amplie com a roda, siga os valores, copie a imagem ou os dados",
    "Steady-state summary": "Resumo permanente",
    "Every value of the steady state in one table": "Todos os valores do regime permanente em uma tabela",
    "Profiles": "Perfis",
    "Drag the instant and the whole line follows": "Arraste o instante, e a linha inteira acompanha",
    "The instants in seconds, minutes, hours or days, in every view":
        "Os instantes em segundos, minutos, horas ou dias, em todas as visões",
    "Flow patterns": "Arranjo de fases",
    "The numbers of the pattern, with a legend that draws each one":
        "Os números do arranjo, com uma legenda que desenha cada um",
    "Calculated variables": "Variáveis calculadas",
    "Hydrate subcooling, from a hydrate curve of the library":
        "Subresfriamento de hidrato, a partir de uma curva da biblioteca",
    "Above zero, the line is where hydrates can form": "Acima de zero, a linha está onde pode haver hidrato",
    "Erosional velocity ratio, margin to wax, slip velocity ... or your own":
        "Velocidade erosional, margem para parafina, deslizamento... ou as suas",
    "Checked as you type, and drawn like any other": "Conferidas enquanto você digita, e desenhadas como as outras",
    "pT profiles": "Perfis pT",
    "Pressure against temperature, with the hydrate curve": "Pressão contra temperatura, com a curva de hidrato",
    "Cooldown": "Resfriamento",
    "From the well shut in to the first section in the hydrate envelope":
        "Do fechamento do poço ao primeiro trecho no envelope de hidratos",
    "Length across, time up: in the envelope or out of it, with liquid or without":
        "Comprimento na horizontal, tempo na vertical: dentro ou fora do envelope, com ou sem líquido",
    "A margin to the envelope gives an earlier answer": "Com uma margem até o envelope, a resposta vem antes",
    "3D": "3D",
    "The line follows the ducts of the model: well, annulus, flowline and riser":
        "A linha segue os dutos do modelo: poço, anular, flowline e riser",
    "Production unit, water and formation, shown or hidden":
        "Unidade de produção, água e formação, à vista ou escondidas",
    "The rock comes from the model, or from your own choice": "A rocha vem do modelo, ou da sua escolha",
    "Lift gas in the annulus, and what each piece of equipment is doing":
        "O gás no anular, e o que cada equipamento está fazendo",
    "After the shutdown: valve closed, pump off, no gas": "Depois da parada: válvula fechada, bomba desligada, sem gás",
    "The pig on its way, estimated from the recorded velocities": "O pig a caminho, estimado pelas velocidades gravadas",
    "Parametrization / VFP": "Parametrização / VFP",
    "Type a series such as 1000:6000:1000 to fill a sweep":
        "Digite uma série, como 1000:6000:1000, para preencher a varredura",
    "Parametric analysis": "Análise paramétrica",
    "Run every combination, then plot the family of curves": "Rode todas as combinações e veja a família de curvas",
    "Continue from a saved state": "Continuar de um estado salvo",
    "A new model goes on where the first one stopped": "Um novo modelo segue de onde o primeiro parou",
    "The new run, on the clock of the whole simulation": "A nova simulação, no relógio da simulação inteira",
    "Case generator": "Gerador de casos",
    "Many models from one: a property, its values, and a case for each":
        "Muitos modelos a partir de um: uma propriedade, seus valores e um caso para cada",
    "Simulation": "Simulação",
    "Batch runs, their status and the engine log as a readable report":
        "Execuções em lote, seu estado e o log do motor como relatório",
    "Multiple results": "Múltiplos resultados",
    "Several cases on the same chart": "Vários casos no mesmo gráfico",
    "Compare models": "Comparar modelos",
    "What is different, and what that did to the results": "O que é diferente, e o que isso fez com os resultados",
    "Networks": "Redes",
    "Equal wells and the line to the platform, from a few numbers":
        "Poços iguais e a linha até a plataforma, a partir de poucos números",
    "Drag from the end of a branch to connect it": "Arraste da ponta de um tramo para ligá-lo",
    "Rates and pressures of each branch, and whether the network converged":
        "Vazões e pressões de cada tramo, e se a rede convergiu",
    "Each branch is a model of its own": "Cada tramo é um modelo próprio",
    "Library": "Biblioteca",
    "Ambient and hydrate profiles, for one model or many": "Perfis de ambiente e de hidrato, para um modelo ou vários",
    "For the whole line, the well only or the subsea part only": "Para toda a linha, só o poço ou só o trecho submarino",
    "Tools": "Ferramentas",
    "Converters from Marlim 2 and FLOWedit, and to TPL/PPL": "Conversores do Marlim 2 e do FLOWedit, e para TPL/PPL",
    "Units": "Unidades",
    "SI, field units or your own choice for each quantity": "SI, unidades de campo ou a sua escolha para cada grandeza",
    "Preferences": "Preferências",
    "Palettes for the charts: Marlim 3, Petrobras, vivid, muted, greyscale or your own":
        "Paletas dos gráficos: Marlim 3, Petrobras, viva, suave, cinza ou a sua",
    "Command palette": "Paleta de comandos",
    "Every action is a few keystrokes away": "Todo comando a poucas teclas de distância",
    "Your way": "Do seu jeito",
    "Light, dark or high contrast": "Claro, escuro ou alto contraste",
    "English or Portuguese, switched live": "Português ou inglês, com troca imediata",
}
