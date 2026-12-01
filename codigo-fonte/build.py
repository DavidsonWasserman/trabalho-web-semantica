#!/usr/bin/env python3
"""
Gerador e validador unificado do Portal Semântico de Perfis Acadêmicos (UFRRJ).

Lê `codigo-fonte/dados_perfis.json` e realiza:
1. Geração determinística do grafo RDF/Turtle `ontologia/dados.ttl`;
2. Geração das páginas HTML individuais em `exemplos/perfis/*.html` com JSON-LD e `<link rel="alternate">`;
3. Validação sintática via `rdflib` de `ontologia.owl`, `taxonomia_pessoas.ttl`, `dados.ttl` e de todos os JSON-LD;
4. Execução das 6 consultas SPARQL (`consultas/consulta01.rq` .. `consulta06.rq`) sobre a união dos grafos;
5. Geração do relatório `consultas/resultados/resultados_sparql.md` e do diretório `index.html`.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any

import rdflib


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_JSON_PATH = ROOT_DIR / "codigo-fonte" / "dados_perfis.json"
ONTOLOGIA_TTL_PATH = ROOT_DIR / "ontologia" / "ontologia.ttl"
ONTOLOGIA_OWL_PATH = ROOT_DIR / "ontologia" / "ontologia.owl"
SKOS_PATH = ROOT_DIR / "ontologia" / "taxonomia_pessoas.ttl"
DADOS_TTL_PATH = ROOT_DIR / "ontologia" / "dados.ttl"
PERFIS_DIR = ROOT_DIR / "exemplos" / "perfis"
CONSULTAS_DIR = ROOT_DIR / "consultas"
RESULTADOS_MD_PATH = CONSULTAS_DIR / "resultados" / "resultados_sparql.md"
INDEX_HTML_PATH = ROOT_DIR / "index.html"
DOCUMENTACAO_HTML_PATH = ROOT_DIR / "documentacao.html"
ARTEFATOS_HTML_PATH = ROOT_DIR / "artefatos.html"
REPO_GITHUB_BASE = "https://github.com/DavidsonWasserman/trabalho-web-semantica/blob/main"


PERGUNTAS_COMPETENCIA = {
    "consulta01.rq": {
        "numero": 1,
        "pergunta": "Quais são os docentes cadastrados e seus respectivos departamentos ou unidades acadêmicas?",
        "explicacao": (
            "Utiliza as classes `acad:Docente`, `acad:Departamento` e `acad:UnidadeAcademica` "
            "conectadas pelas propriedades de objeto `acad:lotadoEm` e `acad:parteDeUnidade`, "
            "além das propriedades de dados `acad:nome`, `acad:cargoOuFuncao`, `acad:nomeOrganizacao` e `acad:sigla`."
        ),
    },
    "consulta02.rq": {
        "numero": 2,
        "pergunta": "Quais discentes pertencem a determinado curso?",
        "explicacao": (
            "Relaciona `acad:Discente` a `acad:Curso` por meio de `acad:matriculadoEm`, "
            "navegando até `acad:UnidadeAcademica` via `acad:oferecidoPorUnidade` e filtrando por "
            "curso (`acad:nomeCurso` contendo 'sistemas de informação')."
        ),
    },
    "consulta03.rq": {
        "numero": 3,
        "pergunta": "Quais docentes atuam em determinada área de pesquisa?",
        "explicacao": (
            "Conecta `acad:Docente` à classe `acad:AreaConhecimento` (subclasse de `skos:Concept`) "
            "via `acad:atuaEmArea`, filtrando pela área 'Dados Abertos' e recuperando as referências "
            "externas LOD (Wikidata e DBpedia) ligadas por `skos:exactMatch`."
        ),
    },
    "consulta04.rq": {
        "numero": 4,
        "pergunta": "Quais docentes e discentes participam de um mesmo projeto de pesquisa?",
        "explicacao": (
            "Consulta multi-entidade que cruza três classes distintas (`acad:ProjetoPesquisa`, "
            "`acad:Docente` e `acad:Discente`) através da propriedade `acad:participaDeProjeto`, "
            "recuperando ainda o curso do discente via `acad:matriculadoEm`."
        ),
    },
    "consulta05.rq": {
        "numero": 5,
        "pergunta": "Quais publicações estão associadas a determinado docente e quem são seus coautores, quando essa informação estiver representada?",
        "explicacao": (
            "Utiliza `acad:Publicacao` e `acad:temAutor` ligando tanto o docente alvo "
            "(Profa. Dra. Ana Exemplo da Silva) quanto os demais autores (`?coautor != ?docente`), "
            "retornando metadados bibliográficos (`acad:tituloPublicacao`, `acad:anoPublicacao`, `acad:doi`) e o papel de cada coautor."
        ),
    },
    "consulta06.rq": {
        "numero": 6,
        "pergunta": "Quais pessoas estão vinculadas a uma unidade acadêmica específica, independentemente de serem docentes ou discentes?",
        "explicacao": (
            "Demonstra Property Paths SPARQL 1.1 (`(acad:lotadoEm/acad:parteDeUnidade)|(acad:matriculadoEm/acad:oferecidoPorUnidade)`) "
            "sobre a superclasse `acad:Pessoa`, unificando docentes e discentes vinculados ao Instituto de Ciências Exatas (ICEx)."
        ),
    },
}


def ttl_str(value: str) -> str:
    """Escapa uma string para literal Turtle com aspas duplas."""
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def esc(value: Any) -> str:
    """Escapa texto para HTML."""
    return html.escape(str(value), quote=True)


def md_code_to_html(text: str) -> str:
    """Escapa texto para HTML convertendo trechos entre crases em <code>...</code>."""
    parts = text.split("`")
    out: list[str] = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(f"<code>{esc(part)}</code>")
        else:
            out.append(esc(part))
    return "".join(out)


def generate_dados_ttl(data: dict[str, Any]) -> str:
    """Gera o conteúdo completo de `ontologia/dados.ttl` a partir do JSON estruturado."""
    proj = data["projeto"]
    ns_acad = proj["namespace_ontologia"]
    ns_pes = proj["namespace_skos"]
    ns_dados = proj["namespace_dados"]

    lines: list[str] = [
        f"@prefix acad:    <{ns_acad}> .",
        f"@prefix pes:     <{ns_pes}> .",
        f"@prefix recurso: <{ns_dados}> .",
        "@prefix foaf:    <http://xmlns.com/foaf/0.1/> .",
        "@prefix schema:  <https://schema.org/> .",
        "@prefix bibo:    <http://purl.org/ontology/bibo/> .",
        "@prefix dcterms: <http://purl.org/dc/terms/> .",
        "@prefix skos:    <http://www.w3.org/2004/02/skos/core#> .",
        "@prefix owl:     <http://www.w3.org/2002/07/owl#> .",
        "@prefix rdf:     <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .",
        "@prefix rdfs:    <http://www.w3.org/2000/01/rdf-schema#> .",
        "@prefix xsd:     <http://www.w3.org/2001/XMLSchema#> .",
        "",
        "#################################################################",
        "#  Metadados do Conjunto de Dados (Linked Open Data)",
        "#################################################################",
        "",
        f"<{ns_dados[:-1]}>",
        "    a owl:Ontology ;",
        f"    owl:imports <{ns_acad[:-1]}> , <{ns_pes[:-1]}> ;",
        f"    dcterms:title {ttl_str(proj['titulo'])}@pt ;",
        f"    dcterms:description {ttl_str('Grafo RDF de perfis acadêmicos de docentes e discentes da UFRRJ com ligações LOD externas.')}@pt ;",
        f"    dcterms:source {ttl_str(proj['fonte'])}@pt ;",
        f"    dcterms:license <{proj['licenca']}> ;",
        f'    dcterms:modified "{proj["data_atualizacao"]}"^^xsd:date .',
        "",
        "#################################################################",
        "#  Instituições, Unidades Acadêmicas, Departamentos e Cursos",
        "#################################################################",
        "",
    ]

    for inst in data["instituicoes"]:
        lines.append(f"recurso:{inst['id']} a owl:NamedIndividual , acad:InstituicaoEnsino , schema:CollegeOrUniversity ;")
        lines.append(f"    acad:nomeOrganizacao {ttl_str(inst['nome'])} ;")
        lines.append(f"    schema:name {ttl_str(inst['nome'])} ;")
        lines.append(f"    acad:sigla {ttl_str(inst['sigla'])} ;")
        lines.append(f"    schema:url <{inst['url']}> ;")
        if inst.get("same_as"):
            same_list = " , ".join(f"<{u}>" for u in inst["same_as"])
            lines.append(f"    owl:sameAs {same_list} ;")
        if inst.get("see_also"):
            see_list = " , ".join(f"<{u}>" for u in inst["see_also"])
            lines.append(f"    rdfs:seeAlso {see_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    for uni in data["unidades_academicas"]:
        lines.append(f"recurso:{uni['id']} a owl:NamedIndividual , acad:UnidadeAcademica ;")
        lines.append(f"    acad:nomeOrganizacao {ttl_str(uni['nome'])} ;")
        lines.append(f"    acad:sigla {ttl_str(uni['sigla'])} ;")
        lines.append(f"    acad:pertenceAInstituicao recurso:{uni['instituicao_id']} ;")
        if uni.get("see_also"):
            see_list = " , ".join(f"<{u}>" for u in uni["see_also"])
            lines.append(f"    rdfs:seeAlso {see_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    for dep in data["departamentos"]:
        lines.append(f"recurso:{dep['id']} a owl:NamedIndividual , acad:Departamento ;")
        lines.append(f"    acad:nomeOrganizacao {ttl_str(dep['nome'])} ;")
        lines.append(f"    acad:sigla {ttl_str(dep['sigla'])} ;")
        lines.append(f"    acad:parteDeUnidade recurso:{dep['unidade_id']} ;")
        lines.append(f"    acad:pertenceAInstituicao recurso:{dep['instituicao_id']} ;")
        if dep.get("see_also"):
            see_list = " , ".join(f"<{u}>" for u in dep["see_also"])
            lines.append(f"    rdfs:seeAlso {see_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    for curso in data["cursos"]:
        lines.append(f"recurso:{curso['id']} a owl:NamedIndividual , acad:Curso ;")
        lines.append(f"    acad:nomeCurso {ttl_str(curso['nome'])} ;")
        lines.append(f"    acad:modalidadeCurso {ttl_str(curso['modalidade'])} ;")
        lines.append(f"    acad:oferecidoPorUnidade recurso:{curso['unidade_id']} ;")
        if curso.get("close_match"):
            cm_list = " , ".join(f"<{u}>" for u in curso["close_match"])
            lines.append(f"    skos:closeMatch {cm_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    lines.extend([
        "#################################################################",
        "#  Áreas de Conhecimento (com links LOD Wikidata / DBpedia)",
        "#################################################################",
        "",
    ])
    for area in data["areas_conhecimento"]:
        lines.append(f"recurso:{area['id']} a owl:NamedIndividual , acad:AreaConhecimento , skos:Concept ;")
        lines.append(f"    acad:nomeArea {ttl_str(area['nome'])} ;")
        lines.append(f"    skos:prefLabel {ttl_str(area['nome'])}@pt ;")
        if area.get("exact_match"):
            em_list = " , ".join(f"<{u}>" for u in area["exact_match"])
            lines.append(f"    skos:exactMatch {em_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    lines.extend([
        "#################################################################",
        "#  Disciplinas, Projetos de Pesquisa e Grupos de Pesquisa",
        "#################################################################",
        "",
    ])
    for disc in data["disciplinas"]:
        lines.append(f"recurso:{disc['id']} a owl:NamedIndividual , acad:Disciplina ;")
        lines.append(f"    acad:nomeDisciplina {ttl_str(disc['nome'])} ;")
        lines.append(f"    acad:codigoDisciplina {ttl_str(disc['codigo'])} .")
        lines.append("")

    for prj in data["projetos_pesquisa"]:
        lines.append(f"recurso:{prj['id']} a owl:NamedIndividual , acad:ProjetoPesquisa ;")
        lines.append(f"    acad:tituloProjeto {ttl_str(prj['titulo'])} ;")
        lines.append(f"    acad:descricaoProjeto {ttl_str(prj['descricao'])} ;")
        lines.append(f"    acad:coordenadoPor recurso:{prj['coordenador_id']} ;")
        if prj.get("see_also"):
            see_list = " , ".join(f"<{u}>" for u in prj["see_also"])
            lines.append(f"    rdfs:seeAlso {see_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    for grp in data["grupos_pesquisa"]:
        lines.append(f"recurso:{grp['id']} a owl:NamedIndividual , acad:GrupoPesquisa ;")
        lines.append(f"    acad:nomeOrganizacao {ttl_str(grp['nome'])} ;")
        lines.append(f"    acad:pertenceAInstituicao recurso:{grp['instituicao_id']} .")
        lines.append("")

    lines.extend([
        "#################################################################",
        "#  Publicações e Trabalhos Acadêmicos (Coautorias)",
        "#################################################################",
        "",
    ])
    for pub in data["publicacoes"]:
        lines.append(f"recurso:{pub['id']} a owl:NamedIndividual , acad:Publicacao ;")
        lines.append(f"    acad:tituloPublicacao {ttl_str(pub['titulo'])} ;")
        lines.append(f"    acad:citacaoBibliografica {ttl_str(pub['citacao'])} ;")
        lines.append(f"    acad:anoPublicacao {pub['ano']} ;")
        if pub.get("doi"):
            lines.append(f"    acad:doi {ttl_str(pub['doi'])} ;")
            lines.append(f"    bibo:doi {ttl_str(pub['doi'])} ;")
        autores_list = " , ".join(f"recurso:{a}" for a in pub["autores"])
        lines.append(f"    acad:temAutor {autores_list} ;")
        if pub.get("see_also"):
            see_list = " , ".join(f"<{u}>" for u in pub["see_also"])
            lines.append(f"    rdfs:seeAlso {see_list} ;")
        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

    lines.extend([
        "#################################################################",
        "#  Perfis de Docentes e Discentes + Formações + Redes Externas",
        "#################################################################",
        "",
    ])
    for perfil in data["perfis"]:
        # Declara explicitamente classe específica + classe base + acad:Pessoa
        # para compatibilidade com consultas SPARQL com ou sem raciocinador ativo.
        if perfil["tipo_perfil"] == "docente":
            classes = ["owl:NamedIndividual", "acad:Docente", "acad:Pessoa"]
        else:
            classes = ["owl:NamedIndividual", perfil["classe_owl"], "acad:Discente", "acad:Pessoa"]

        lines.append(f"recurso:{perfil['id']} a {' , '.join(classes)} ;")
        lines.append(f"    acad:nome {ttl_str(perfil['nome'])} ;")
        lines.append(f"    foaf:name {ttl_str(perfil['nome'])} ;")
        lines.append(f"    acad:cargoOuFuncao {ttl_str(perfil['cargo'])} ;")
        lines.append(f"    acad:email {ttl_str(perfil['email'])} ;")
        lines.append(f"    foaf:mbox <mailto:{perfil['email']}> ;")
        lines.append(f"    acad:apresentacao {ttl_str(perfil['apresentacao'])} ;")
        lines.append(f'    acad:paginaPessoal "{perfil["pagina_pessoal"]}"^^xsd:anyURI ;')
        lines.append(f'    foaf:homepage <{perfil["pagina_pessoal"]}> ;')
        lines.append(f'    acad:orcid "{perfil["orcid"]}"^^xsd:anyURI ;')
        lines.append(f'    acad:lattes "{perfil["lattes"]}"^^xsd:anyURI ;')
        lines.append(f"    rdfs:seeAlso <{perfil['orcid']}> , <{perfil['lattes']}> ;")
        lines.append(f"    acad:vinculadoAUnidade recurso:{perfil['unidade_id']} ;")

        if perfil["tipo_perfil"] == "docente":
            lines.append(f"    acad:lotadoEm recurso:{perfil['departamento_id']} ;")
            if perfil.get("areas_atuacao"):
                areas_str = " , ".join(f"recurso:{a}" for a in perfil["areas_atuacao"])
                lines.append(f"    acad:atuaEmArea {areas_str} ;")
            if perfil.get("disciplinas"):
                disc_str = " , ".join(f"recurso:{d}" for d in perfil["disciplinas"])
                lines.append(f"    acad:leciona {disc_str} ;")
        else:
            lines.append(f"    acad:matriculadoEm recurso:{perfil['curso_id']} ;")
            lines.append(f"    acad:anoIngresso {perfil['ano_ingresso']} ;")
            lines.append(f"    acad:periodoAtual {ttl_str(perfil['periodo_atual'])} ;")

        if perfil.get("areas_interesse"):
            int_str = " , ".join(f"recurso:{a}" for a in perfil["areas_interesse"])
            lines.append(f"    acad:temInteresseEm {int_str} ;")
        if perfil.get("projetos"):
            prj_str = " , ".join(f"recurso:{p}" for p in perfil["projetos"])
            lines.append(f"    acad:participaDeProjeto {prj_str} ;")
        if perfil.get("grupos"):
            grp_str = " , ".join(f"recurso:{g['grupo_id']}" for g in perfil["grupos"])
            lines.append(f"    acad:membroDeGrupo {grp_str} ;")
        if perfil.get("classificacoes_skos"):
            skos_str = " , ".join(perfil["classificacoes_skos"])
            lines.append(f"    acad:possuiClassificacaoSKOS {skos_str} ;")
        if perfil.get("formacoes"):
            form_str = " , ".join(f"recurso:{f['id']}" for f in perfil["formacoes"])
            lines.append(f"    acad:possuiFormacao {form_str} ;")
        if perfil.get("redes"):
            rede_str = " , ".join(f"recurso:{r['id']}" for r in perfil["redes"])
            lines.append(f"    acad:possuiPerfilRede {rede_str} ;")

        lines[-1] = lines[-1].rstrip(" ;") + " ."
        lines.append("")

        for f in perfil.get("formacoes", []):
            lines.append(f"recurso:{f['id']} a owl:NamedIndividual , acad:FormacaoAcademica ;")
            lines.append(f"    acad:grauFormacao {ttl_str(f['grau'])} ;")
            lines.append(f"    acad:cursoFormacao {ttl_str(f['curso'])} ;")
            lines.append(f"    acad:anoConclusao {f['ano_conclusao']} ;")
            lines.append(f"    acad:descricaoFormacao {ttl_str(f['descricao'])} ;")
            lines.append(f"    acad:realizadaEmInstituicao recurso:{f['instituicao_id']} .")
            lines.append("")

        for r in perfil.get("redes", []):
            lines.append(f"recurso:{r['id']} a owl:NamedIndividual , acad:RedeAcademica ;")
            lines.append(f"    acad:nomeRede {ttl_str(r['nome'])} ;")
            lines.append(f'    acad:urlRede "{r["url"]}"^^xsd:anyURI .')
            lines.append("")

    return "\n".join(lines)


def build_jsonld_for_profile(
    perfil: dict[str, Any],
    data: dict[str, Any],
    lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Monta um bloco JSON-LD Schema.org + acad + pes válido para embutir no HTML do perfil."""
    proj = data["projeto"]
    inst = lookup["instituicoes"][perfil["instituicao_id"]]
    uni = lookup["unidades"][perfil["unidade_id"]]

    knows_about = [
        {
            "@id": f"{proj['namespace_dados']}{aid}",
            "@type": "DefinedTerm",
            "name": lookup["areas"][aid]["nome"],
            "sameAs": lookup["areas"][aid].get("exact_match", []),
        }
        for aid in perfil.get("areas_interesse", [])
    ]

    same_as_links = [
        perfil["orcid"],
        perfil["lattes"],
    ]

    jsonld: dict[str, Any] = {
        "@context": {
            "@vocab": "https://schema.org/",
            "acad": proj["namespace_ontologia"],
            "pes": proj["namespace_skos"],
            "recurso": proj["namespace_dados"],
        },
        "@id": f"{proj['namespace_dados']}{perfil['id']}",
        "@type": ["Person", f"acad:{'Docente' if perfil['tipo_perfil'] == 'docente' else 'Discente'}"],
        "name": perfil["nome"],
        "jobTitle": perfil["cargo"],
        "email": f"mailto:{perfil['email']}",
        "url": perfil["pagina_pessoal"],
        "description": perfil["apresentacao"],
        "sameAs": same_as_links,
        "affiliation": {
            "@id": f"{proj['namespace_dados']}{inst['id']}",
            "@type": "CollegeOrUniversity",
            "name": inst["nome"],
            "alternateName": inst["sigla"],
            "sameAs": inst.get("same_as", []),
        },
        "memberOf": {
            "@id": f"{proj['namespace_dados']}{uni['id']}",
            "@type": "Organization",
            "name": uni["nome"],
        },
        "knowsAbout": knows_about,
        "additionalType": perfil.get("classificacoes_skos", []),
    }

    if perfil["tipo_perfil"] == "docente":
        dep = lookup["departamentos"][perfil["departamento_id"]]
        jsonld["worksFor"] = {
            "@id": f"{proj['namespace_dados']}{dep['id']}",
            "@type": "Organization",
            "name": dep["nome"],
        }
    else:
        curso = lookup["cursos"][perfil["curso_id"]]
        jsonld["hasCredential"] = {
            "@type": "EducationalOccupationalCredential",
            "name": curso["nome"],
        }

    return jsonld


def render_profile_html(
    perfil: dict[str, Any],
    data: dict[str, Any],
    lookup: dict[str, dict[str, Any]],
) -> str:
    """Gera a página HTML individual de um perfil com visão operacional e modo semântico."""
    proj = data["projeto"]
    inst = lookup["instituicoes"][perfil["instituicao_id"]]
    uni = lookup["unidades"][perfil["unidade_id"]]
    is_docente = perfil["tipo_perfil"] == "docente"

    jsonld = build_jsonld_for_profile(perfil, data, lookup)
    jsonld_str = json.dumps(jsonld, ensure_ascii=False, indent=2)
    header = render_site_header(proj, "perfil", root_prefix="../../")

    # Barra de troca rápida entre perfis (1 clique)
    switcher_links: list[str] = []
    for p in data["perfis"]:
        short_name = f"{p['nome'].split(' ')[0]} {p['nome'].split(' ')[-1]}"
        curr_attr = ' aria-current="page"' if p["id"] == perfil["id"] else ""
        switcher_links.append(
            f'<a href="{esc(p["slug"])}.html"{curr_attr}>{esc(short_name)}</a>'
        )

    # Formação acadêmica
    formacoes_html = "\n".join(
        f"<li><strong>{esc(f['grau'])} em {esc(f['curso'])}</strong> — {esc(f['instituicao_nome'])} ({esc(f['ano_conclusao'])}).</li>"
        if is_docente
        else f"<li><strong>{esc(f['curso'])}</strong> — {esc(f['instituicao_nome'])}.</li><li>Ingresso: {esc(perfil['ano_ingresso'])} · Período atual: {esc(perfil['periodo_atual'])}.</li>"
        for f in perfil.get("formacoes", [])
    )

    # Áreas: clique principal filtra colegas na mesma área; link ↗ leva à Wikidata (LOD)
    areas_ids = perfil.get("areas_atuacao", []) if is_docente else perfil.get("areas_interesse", [])
    areas_items: list[str] = []
    for aid in areas_ids:
        area = lookup["areas"][aid]
        ext = area.get("exact_match", [])
        ext_link = ""
        if ext:
            ext_link = (
                f'<a class="area-ext-link" href="{esc(ext[0])}" target="_blank" rel="noopener noreferrer" '
                f'aria-label="{esc(area["nome"])} na Wikidata (abre em nova aba)">↗</a>'
            )
        areas_items.append(
            '<li class="area-pill-group">'
            f'<a class="area-main-link" href="../../index.html?area={esc(aid)}">{esc(area["nome"])}</a>'
            f"{ext_link}</li>"
        )
    areas_html = "\n".join(areas_items)

    # Disciplinas (somente docente)
    disciplinas_section = ""
    if is_docente:
        disc_items = "\n".join(
            f"<li>{esc(lookup['disciplinas'][did]['nome'])} ({esc(lookup['disciplinas'][did]['codigo'])})</li>"
            for did in perfil.get("disciplinas", [])
        )
        disciplinas_section = (
            '<section class="card"><h2>Disciplinas</h2>'
            f'<ul class="clean-list">{disc_items}</ul></section>'
        )

    # Projetos e grupos de pesquisa com links diretos para os colegas participantes
    projetos_items: list[str] = []
    for pid in perfil.get("projetos", []):
        pr = lookup["projetos"][pid]
        colegas_links = [
            f'<a href="{esc(p["slug"])}.html">{esc(p["nome"])}</a>'
            for p in data["perfis"]
            if p["id"] != perfil["id"] and pid in p.get("projetos", [])
        ]
        colegas_txt = (
            f"<br><small>Participantes relacionados: {', '.join(colegas_links)}</small>"
            if colegas_links
            else ""
        )
        projetos_items.append(
            f"<li><strong>{esc(pr['titulo'])}</strong> — {esc(pr['descricao'])}{colegas_txt}</li>"
        )
    for g in perfil.get("grupos", []):
        grp = lookup["grupos"][g["grupo_id"]]
        membros_links = [
            f'<a href="{esc(p["slug"])}.html">{esc(p["nome"])}</a>'
            for p in data["perfis"]
            if p["id"] != perfil["id"] and any(mg["grupo_id"] == g["grupo_id"] for mg in p.get("grupos", []))
        ]
        membros_txt = (
            f"<br><small>Outros membros: {', '.join(membros_links)}</small>"
            if membros_links
            else ""
        )
        projetos_items.append(
            f"<li><strong>{esc(grp['nome'])}</strong> — {esc(g['papel'])}.{membros_txt}</li>"
        )
    for ativ in perfil.get("atividades_extra", []):
        projetos_items.append(f"<li>{esc(ativ)}</li>")
    projetos_html = "\n".join(projetos_items)

    # Publicações onde o perfil é autor + links para coautores
    pubs_perfil = [
        pub for pub in data["publicacoes"] if perfil["id"] in pub.get("autores", [])
    ]
    pub_items: list[str] = []
    for pub in pubs_perfil:
        coautores_links = []
        for aid in pub["autores"]:
            if aid != perfil["id"]:
                coautor = lookup["perfis"][aid]
                coautores_links.append(
                    f'<a href="{esc(coautor["slug"])}.html">{esc(coautor["nome"])}</a>'
                )
        coautor_txt = (
            f"<br><small>Coautores: {', '.join(coautores_links)}</small>"
            if coautores_links
            else ""
        )
        doi_txt = f" · DOI: <code>{esc(pub['doi'])}</code>" if pub.get("doi") else ""
        pub_items.append(f"<li>{esc(pub['citacao'])}{doi_txt}{coautor_txt}</li>")
    pubs_html = "\n".join(pub_items) if pub_items else "<li>Nenhuma publicação cadastrada.</li>"

    # Vínculo institucional navegável
    if is_docente:
        dep = lookup["departamentos"][perfil["departamento_id"]]
        dep_ou_curso_label = "Departamento"
        dep_ou_curso_val = dep["nome"]
        vinculo_id = dep["id"]
    else:
        curso = lookup["cursos"][perfil["curso_id"]]
        dep_ou_curso_label = "Curso"
        dep_ou_curso_val = curso["nome"]
        vinculo_id = curso["id"]

    # Classificações SKOS
    skos_tags = "\n".join(
        f"<li><code>{esc(s)}</code></li>" for s in perfil.get("classificacoes_skos", [])
    )

    # Redes externas
    redes_html = "\n".join(
        f'<li><a href="{esc(r["url"])}" rel="me" target="_blank" rel="noopener noreferrer">{esc(r["nome"])}</a></li>'
        for r in perfil.get("redes", [])
    )

    recurso_uri = f"{proj['namespace_dados']}{perfil['id']}"
    eyebrow_label = "Perfil de docente" if is_docente else "Perfil de discente"
    tipo_grupo_label = "Docentes" if is_docente else "Discentes"
    tipo_slug = "docente" if is_docente else "discente"
    areas_title = "Áreas de atuação e interesses" if is_docente else "Áreas de interesse"
    proj_title = "Projetos e grupos de pesquisa" if is_docente else "Projetos, grupos e atividades"
    pubs_title = "Publicações selecionadas" if is_docente else "Produções e trabalhos"
    list_tag = "ol" if is_docente else "ul"

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Perfil acadêmico de {esc(perfil['nome'])} — {esc(inst['sigla'])}.">
  <title>{esc(perfil['nome'])} | {esc(proj['titulo'])}</title>
  <link rel="stylesheet" href="../../estilos.css">
  <link rel="alternate" type="text/turtle" href="../../ontologia/dados.ttl" title="Dados RDF (Turtle)">
  <script src="../../portal.js" defer></script>
  <script type="application/ld+json">
{jsonld_str}
  </script>
</head>
<body data-default-semantic="false">
{header}

  <main id="conteudo-principal" tabindex="-1">
    <nav class="breadcrumb" aria-label="Caminho de navegação">
      <a href="../../index.html">Portal</a>
      <span aria-hidden="true">/</span>
      <a href="../../index.html?tipo={tipo_slug}">{tipo_grupo_label}</a>
      <span aria-hidden="true">/</span>
      <span aria-current="page">{esc(perfil['nome'])}</span>
    </nav>

    <nav class="quick-switcher" aria-label="Acesso rápido a perfis">
      <span class="quick-switcher-label">Perfis relacionados:</span>
      {''.join(switcher_links)}
    </nav>

    <section class="profile-heading" aria-labelledby="nome">
      <img class="profile-photo" src="../../foto-exemplo.svg" alt="Avatar ilustrativo de {esc(perfil['nome'])}" width="140" height="140">
      <div>
        <p class="eyebrow">{eyebrow_label}</p>
        <h1 id="nome">{esc(perfil['nome'])}</h1>
        <p class="role">{esc(perfil['cargo'])}</p>
        <p class="quick-info">{esc(perfil['resumo_topo'])}</p>
      </div>
    </section>

    <div class="layout">
      <div>
        <section class="card">
          <h2>Apresentação</h2>
          <p>{esc(perfil['apresentacao'])}</p>
        </section>

        <section class="card">
          <h2>Formação acadêmica</h2>
          <ul class="clean-list">
            {formacoes_html}
          </ul>
        </section>

        <section class="card">
          <h2>{areas_title}</h2>
          <ul class="tag-list">
            {areas_html}
          </ul>
          <p class="note">Clique no nome da área para filtrar outros perfis com interesse em comum ou em ↗ para abrir o conceito na Wikidata.</p>
          <p class="note semantic-only">Equivalência conceitual LOD declarada via <code>skos:exactMatch</code>.</p>
        </section>

        {disciplinas_section}

        <section class="card">
          <h2>{proj_title}</h2>
          <ul class="clean-list">
            {projetos_html}
          </ul>
        </section>

        <section class="card">
          <h2>{pubs_title}</h2>
          <{list_tag} class="clean-list">
            {pubs_html}
          </{list_tag}>
        </section>
      </div>

      <aside>
        <section class="card">
          <h2>Vínculo institucional</h2>
          <dl class="contact-list">
            <div><dt>Instituição</dt><dd><a href="{esc(inst['url'])}" target="_blank" rel="noopener noreferrer">{esc(inst['sigla'])} — {esc(inst['nome'])}</a></dd></div>
            <div><dt>Unidade</dt><dd>{esc(uni['nome'])} ({esc(uni['sigla'])})</dd></div>
            <div><dt>{dep_ou_curso_label}</dt><dd><a href="../../index.html?vinculo={esc(vinculo_id)}">{esc(dep_ou_curso_val)}</a></dd></div>
            <div><dt>E-mail</dt><dd><a href="mailto:{esc(perfil['email'])}">{esc(perfil['email'])}</a></dd></div>
          </dl>
        </section>

        <section class="card">
          <h2>Página pessoal</h2>
          <p><a href="{esc(perfil['pagina_pessoal'])}" target="_blank" rel="noopener noreferrer">Acesse a página pessoal</a></p>
          <p class="note">URL institucional canônica deste perfil acadêmico.</p>
        </section>

        <section class="card">
          <h2>Redes e perfis acadêmicos</h2>
          <ul class="social-links">
            {redes_html}
          </ul>
          <p class="note semantic-only">Identificadores acadêmicos conectados via <code>rdfs:seeAlso</code> e <code>schema:sameAs</code>.</p>
        </section>

        <section class="card semantic-only" id="metadados-lod">
          <h2>Metadados Semânticos &amp; LOD</h2>
          <p class="note">URI do recurso no grafo RDF:</p>
          <p class="lod-uri">{esc(recurso_uri)}</p>
          <p class="note">Classificação SKOS (<code>pes:</code>):</p>
          <ul class="tag-list">
            {skos_tags}
          </ul>
          <p class="note" style="margin-top:.75rem;">
            <a href="../../ontologia/dados.ttl">Baixar dados.ttl</a> ·
            <a href="../../ontologia/ontologia.ttl">Ontologia (.ttl)</a> ·
            <a href="../../ontologia/ontologia.owl">Ontologia (.owl)</a>
          </p>
          <details class="jsonld-details">
            <summary>Ver JSON-LD embutido nesta página</summary>
            <pre class="code-box">{esc(jsonld_str)}</pre>
          </details>
        </section>
      </aside>
    </div>
  </main>

  <footer class="site-footer">
    <span>{esc(inst['sigla'])} · {esc(uni['nome'])} ({esc(uni['sigla'])}) · Licença: <a href="{esc(proj['licenca'])}" target="_blank" rel="noopener noreferrer">CC BY 4.0</a> · Atualizado em {esc(proj['data_atualizacao'])}.</span>
    <button type="button" class="btn-outline" data-enable-semantic="metadados-lod">Inspecionar metadados LOD desta página</button>
  </footer>
</body>
</html>
"""


def run_sparql_queries(graph: rdflib.Graph) -> list[dict[str, Any]]:
    """Executa as 6 consultas SPARQL de `consultas/consulta01.rq`..`consulta06.rq`."""
    results: list[dict[str, Any]] = []
    for filename, meta in sorted(PERGUNTAS_COMPETENCIA.items()):
        rq_path = CONSULTAS_DIR / filename
        query_text = rq_path.read_text(encoding="utf-8")
        qres = graph.query(query_text)
        vars_list = [str(v) for v in qres.vars]
        rows: list[list[str]] = []
        for row in qres:
            formatted_row: list[str] = []
            for cell in row:
                if cell is None:
                    formatted_row.append("-")
                elif isinstance(cell, rdflib.URIRef):
                    formatted_row.append(str(cell))
                else:
                    formatted_row.append(str(cell))
            rows.append(formatted_row)
        results.append({
            "arquivo": filename,
            "numero": meta["numero"],
            "pergunta": meta["pergunta"],
            "explicacao": meta["explicacao"],
            "sparql": query_text.strip(),
            "vars": vars_list,
            "rows": rows,
        })
    return results


def compact_uri(val: str, proj: dict[str, Any]) -> str:
    """Abrevia prefixos longos para exibição legível nas tabelas Markdown e HTML."""
    replacements = [
        (proj["namespace_dados"], "recurso:"),
        (proj["namespace_ontologia"], "acad:"),
        (proj["namespace_skos"], "pes:"),
        ("http://www.wikidata.org/entity/", "wd:"),
        ("http://dbpedia.org/resource/", "dbr:"),
    ]
    for full, prefix in replacements:
        if val.startswith(full):
            return val.replace(full, prefix, 1)
    return val


def generate_resultados_md(sparql_results: list[dict[str, Any]], proj: dict[str, Any]) -> str:
    """Gera `consultas/resultados/resultados_sparql.md` com as 6 perguntas, queries e tabelas."""
    lines: list[str] = [
        "# Resultados das Consultas SPARQL (Perguntas de Competência)",
        "",
        "Este documento foi gerado automaticamente por `codigo-fonte/build.py` utilizando `rdflib` sobre a união dos grafos:",
        "- `ontologia/ontologia.ttl` (e sua contraparte RDF/XML em `ontologia/ontologia.owl`)",
        "- `ontologia/taxonomia_pessoas.ttl`",
        "- `ontologia/dados.ttl`",
        "",
        f"**Data da última execução:** {proj['data_atualizacao']}",
        "",
        "---",
        "",
    ]

    for item in sparql_results:
        lines.append(f"## {item['numero']}. {item['pergunta']}")
        lines.append("")
        lines.append(f"**Arquivo:** `consultas/{item['arquivo']}`")
        lines.append("")
        lines.append(f"**Classes e propriedades utilizadas:** {item['explicacao']}")
        lines.append("")
        lines.append("### Consulta SPARQL")
        lines.append("```sparql")
        lines.append(item["sparql"])
        lines.append("```")
        lines.append("")
        lines.append(f"### Resultado obtido ({len(item['rows'])} registro(s))")
        lines.append("")
        if item["rows"]:
            header = "| " + " | ".join(f"`{v}`" for v in item["vars"]) + " |"
            sep = "| " + " | ".join("---" for _ in item["vars"]) + " |"
            lines.append(header)
            lines.append(sep)
            for row in item["rows"]:
                cells = [compact_uri(c, proj).replace("|", "\\|") for c in row]
                lines.append("| " + " | ".join(cells) + " |")
        else:
            lines.append("*Nenhum resultado retornado.*")
        lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)


def render_site_header(
    proj: dict[str, Any],
    active_page: str,
    root_prefix: str = "",
    triples_count: int | None = None,
) -> str:
    """Renderiza o cabeçalho operacional compacto e a barra recolhível de Web Semântica."""
    is_home = active_page == "index.html"
    is_semantic_page = active_page in ("documentacao.html", "artefatos.html")

    if is_home:
        op_links = [
            ("index.html", "Pessoas", ' data-nav-filter="todos"', active_page == "index.html"),
            ("#docentes", "Docentes", ' data-nav-filter="docente"', False),
            ("#discentes", "Discentes", ' data-nav-filter="discente"', False),
            ("#projetos", "Projetos &amp; Grupos", "", False),
            ("#publicacoes", "Publicações", "", False),
        ]
    else:
        op_links = [
            (f"{root_prefix}index.html", "Pessoas", "", False),
            (f"{root_prefix}index.html?tipo=docente", "Docentes", "", False),
            (f"{root_prefix}index.html?tipo=discente", "Discentes", "", False),
            (f"{root_prefix}index.html#projetos", "Projetos &amp; Grupos", "", False),
            (f"{root_prefix}index.html#publicacoes", "Publicações", "", False),
        ]

    op_html = "\n          ".join(
        f'<li><a href="{href}"{extra}{" aria-current=\"page\"" if current else ""}>{label}</a></li>'
        for href, label, extra, current in op_links
    )

    sem_links = [
        (f"{root_prefix}documentacao.html", "Documentação &amp; Diagrama", active_page == "documentacao.html"),
        (f"{root_prefix}artefatos.html", "Ontologia, RDF &amp; SPARQL", active_page == "artefatos.html"),
        (f"{root_prefix}ontologia/dados.ttl", "Dados RDF (.ttl)", False),
        (f"{root_prefix}ontologia/ontologia.ttl", "Ontologia (.ttl)", False),
        (f"{root_prefix}ontologia/ontologia.owl", "Ontologia (.owl)", False),
    ]
    sem_html = "\n          ".join(
        f'<li><a href="{href}"{" aria-current=\"page\"" if current else ""}>{label}</a></li>'
        for href, label, current in sem_links
    )

    hidden_attr = "" if is_semantic_page else " hidden"
    pressed_val = "true" if is_semantic_page else "false"
    btn_text = "Modo Web Semântica: Ativo" if is_semantic_page else "Modo Web Semântica"
    triples_badge = (
        f'<span class="semantic-meta-badge">Grafo validado: <strong>{triples_count} triplas</strong> · OWL 2 + SKOS</span>'
        if triples_count is not None
        else '<span class="semantic-meta-badge">Camada LOD · OWL 2 + W3C SKOS + JSON-LD</span>'
    )

    return f"""  <a href="#conteudo-principal" class="skip-link visually-hidden">Ir para o conteúdo principal</a>
  <header class="site-header">
    <div class="header-inner">
      <div class="header-bar">
        <div class="brand-block">
          <a href="{root_prefix}index.html" class="site-title">{esc(proj['titulo'])}</a>
          <p class="site-subtitle">{esc(proj['subtitulo'])}</p>
        </div>
        <div class="header-controls">
          <nav class="op-nav" aria-label="Navegação do portal">
            <ul>
              {op_html}
            </ul>
          </nav>
          <button
            id="toggle-semantic-btn"
            class="semantic-toggle-btn"
            type="button"
            aria-expanded="{pressed_val}"
            aria-pressed="{pressed_val}"
            aria-controls="semantic-toolbar"
          >
            <span class="semantic-dot" aria-hidden="true"></span>
            <span class="semantic-label">{btn_text}</span>
          </button>
        </div>
      </div>
    </div>
    <nav id="semantic-toolbar" class="semantic-toolbar" aria-label="Ferramentas de Web Semântica e Linked Open Data"{hidden_attr}>
      <div class="semantic-toolbar-inner">
        <ul class="semantic-toolbar-links">
          {sem_html}
        </ul>
        {triples_badge}
      </div>
    </nav>
  </header>"""


def render_documentacao_html(data: dict[str, Any], triples_count: int) -> str:
    """Gera `documentacao.html` na raiz com diagrama, vocabulários, dicionário e decisões."""
    proj = data["projeto"]
    header = render_site_header(proj, "documentacao.html", triples_count=triples_count)
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Documentação da Ontologia, Vocabulários e Decisões de Modelagem — {esc(proj['titulo'])}.">
  <title>Documentação &amp; Diagrama | {esc(proj['titulo'])}</title>
  <link rel="stylesheet" href="estilos.css">
  <script src="portal.js" defer></script>
</head>
<body data-default-semantic="true">
{header}

  <main id="conteudo-principal" tabindex="-1">
    <section class="card">
      <p class="eyebrow">Documentação Técnica e Modelagem Semântica</p>
      <h1>Diagrama, Ontologia e Vocabulários</h1>
      <p>
        Esta página reúne a arquitetura semântica que sustenta o portal. Os arquivos completos em Markdown estão disponíveis no repositório GitHub para consulta detalhada.
      </p>
      <p>
        <a class="btn-outline" href="index.html">← Voltar ao Portal Operacional</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/proposta/descricao.md" target="_blank" rel="noopener noreferrer">Proposta (descricao.md) ↗</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/proposta/decisoes-modelagem.md" target="_blank" rel="noopener noreferrer">Decisões e IA (decisoes-modelagem.md) ↗</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/documentacao/dicionario-dados.md" target="_blank" rel="noopener noreferrer">Dicionário de Dados ↗</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/documentacao/vocabularios.md" target="_blank" rel="noopener noreferrer">Vocabulários ↗</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/documentacao/ontologia.md" target="_blank" rel="noopener noreferrer">Ontologia (ontologia.md) ↗</a>
      </p>
    </section>

    <section class="card">
      <h2>1. Diagrama Conceitual e da Ontologia (<code>acad:</code>)</h2>
      <p class="note">Triângulos vazados indicam herança (<code>rdfs:subClassOf</code>); setas sólidas indicam propriedades de objeto (<code>owl:ObjectProperty</code>).</p>
      <p>
        <a class="btn-outline" href="documentacao/diagrama.svg">Abrir diagrama SVG</a>
        <a class="btn-outline" href="documentacao/diagrama.png">Abrir diagrama PNG</a>
      </p>
      <div class="diagram-wrap">
        <img src="documentacao/diagrama.svg" alt="Diagrama da Ontologia de Perfis Acadêmicos (acad:)" width="1180" height="780">
      </div>
    </section>

    <section class="card">
      <h2>2. Vocabulários Reutilizados e Taxonomia SKOS (<code>pes:</code>)</h2>
      <div style="overflow-x:auto;">
        <table class="data-table">
          <thead>
            <tr><th scope="col">Vocabulário</th><th scope="col">Prefixo</th><th scope="col">Uso e Alinhamento no Projeto</th></tr>
          </thead>
          <tbody>
            <tr><td><strong>FOAF</strong></td><td><code>foaf:</code></td><td>Base de agentes, organizações e projetos (<code>acad:Pessoa ⊑ foaf:Person</code>, <code>acad:nome ⊑ foaf:name</code>, <code>foaf:mbox</code>).</td></tr>
            <tr><td><strong>Schema.org</strong></td><td><code>schema:</code></td><td>Interoperabilidade web e JSON-LD embutido nas páginas (<code>Person</code>, <code>CollegeOrUniversity</code>, <code>ScholarlyArticle</code>, <code>knowsAbout</code>).</td></tr>
            <tr><td><strong>W3C SKOS</strong></td><td><code>skos:</code></td><td>Taxonomia facetada de pessoas (<code>pes:Vinculo</code>, <code>pes:Atuacao</code>, <code>pes:Condicao</code>) e ligação de áreas via <code>skos:exactMatch</code> / <code>skos:closeMatch</code>.</td></tr>
            <tr><td><strong>BIBO</strong></td><td><code>bibo:</code></td><td>Alinhamento bibliográfico (<code>acad:Publicacao ⊑ bibo:AcademicArticle</code>, <code>bibo:doi</code>).</td></tr>
            <tr><td><strong>DC Terms</strong></td><td><code>dcterms:</code></td><td>Metadados de proveniência, fonte, data de atualização e licença (CC BY 4.0).</td></tr>
            <tr><td><strong>VIVO (Referência)</strong></td><td><code>vivo:</code></td><td>Referência conceitual analisada na pesquisa; optamos por ontologia de aplicação própria mais enxuta em vez de importar o núcleo BFO/IAO completo.</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <h2>3. Decisões Críticas de Modelagem e Política LOD</h2>
      <ul class="clean-list">
        <li><strong>Hash URIs no GitHub Pages:</strong> Como o GitHub Pages é estático (sem HTTP 303), usamos Hash URIs apontando para os documentos publicados (<code>.../ontologia/dados.ttl#Recurso</code>) com <code>&lt;link rel="alternate" type="text/turtle"&gt;</code> no HTML.</li>
        <li><strong>Política criteriosa para <code>owl:sameAs</code>:</strong> <code>owl:sameAs</code> é usado exclusivamente para identidade estrita na <code>recurso:UFRRJ</code> (Wikidata <code>Q7834196</code> e DBpedia). Áreas usam <code>skos:exactMatch</code>, cursos usam <code>skos:closeMatch</code> e perfis demonstrativos usam <code>rdfs:seeAlso</code> para ORCID/Lattes/OpenAlex.</li>
        <li><strong>Não-disjunção entre Docente e Discente:</strong> <code>acad:Docente</code> e <code>acad:Discente</code> não foram declaradas disjuntas porque um docente pode estar matriculado em curso de pós-graduação.</li>
        <li><strong>Compatibilidade com Protégé / HermiT:</strong> Restrições de cardinalidade OWL utilizam <code>xsd:integer</code> (em vez de <code>xsd:gYear</code>) para evitar erros no raciocinador HermiT.</li>
        <li><strong>Classes Definidas (Inferência OWL):</strong> <code>acad:PesquisadorEmProjeto</code> e <code>acad:AutorAcademico</code> são inferidas automaticamente via <code>owl:equivalentClass</code>.</li>
      </ul>
    </section>

    <section class="card">
      <h2>4. Dicionário Resumido de Classes e Principais Propriedades</h2>
      <div style="overflow-x:auto;">
        <table class="data-table">
          <thead>
            <tr><th scope="col">Classe / Propriedade</th><th scope="col">Domínio → Alcance / Restrição</th><th scope="col">Descrição</th></tr>
          </thead>
          <tbody>
            <tr><td><code>acad:Docente</code></td><td><code>lotadoEm min 1 Departamento</code></td><td>Professor/pesquisador vinculado a departamento acadêmico.</td></tr>
            <tr><td><code>acad:Discente</code></td><td><code>matriculadoEm min 1 Curso</code></td><td>Estudante matriculado em graduação ou pós-graduação.</td></tr>
            <tr><td><code>acad:Publicacao</code></td><td><code>temAutor min 1 Pessoa</code>; <code>titulo</code> e <code>ano</code> (<code>1</code>)</td><td>Artigo/produção acadêmica permitindo consulta de coautorias.</td></tr>
            <tr><td><code>acad:lotadoEm</code> / <code>acad:parteDeUnidade</code></td><td><code>Docente → Departamento → UnidadeAcademica</code></td><td>Hierarquia institucional docente até o ICEx.</td></tr>
            <tr><td><code>acad:matriculadoEm</code> / <code>acad:oferecidoPorUnidade</code></td><td><code>Discente → Curso → UnidadeAcademica</code></td><td>Hierarquia institucional discente até o ICEx.</td></tr>
            <tr><td><code>acad:participaDeProjeto</code></td><td><code>Pessoa → ProjetoPesquisa</code></td><td>Liga docentes e discentes a projetos de pesquisa em comum.</td></tr>
            <tr><td><code>acad:possuiClassificacaoSKOS</code></td><td><code>Pessoa → skos:Concept</code></td><td>Associa o perfil aos conceitos facetados de <code>pes:</code>.</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <span>Trabalho de Web Semântica e Linked Open Data — Departamento de Computação / ICEx / UFRRJ · Atualizado em {esc(proj['data_atualizacao'])}.</span>
    <a class="btn-outline" href="index.html">← Voltar ao Portal Operacional</a>
  </footer>
</body>
</html>
"""


def render_artefatos_html(
    data: dict[str, Any],
    sparql_results: list[dict[str, Any]],
    triples_count: int,
) -> str:
    """Gera `artefatos.html` exibindo ontologia, SKOS, dados RDF e queries SPARQL formatados."""
    proj = data["projeto"]
    header = render_site_header(proj, "artefatos.html", triples_count=triples_count)

    ont_ttl_txt = ONTOLOGIA_TTL_PATH.read_text(encoding="utf-8")
    ont_owl_txt = ONTOLOGIA_OWL_PATH.read_text(encoding="utf-8")
    skos_txt = SKOS_PATH.read_text(encoding="utf-8")
    dados_ttl_txt = DADOS_TTL_PATH.read_text(encoding="utf-8")

    sparql_sections: list[str] = []
    for item in sparql_results:
        headers = "".join(f'<th scope="col">{esc(v)}</th>' for v in item["vars"])
        body_rows = ""
        for r in item["rows"]:
            tds = "".join(f"<td><code>{esc(compact_uri(c, proj))}</code></td>" for c in r)
            body_rows += f"<tr>{tds}</tr>"
        sparql_sections.append(f"""
        <div class="sparql-item">
          <h3>{item['numero']}. {esc(item['pergunta'])}</h3>
          <p class="note">{md_code_to_html(item['explicacao'])}</p>
          <p>
            <a class="btn-outline" href="consultas/{esc(item['arquivo'])}">Arquivo bruto ({esc(item['arquivo'])})</a>
            <a class="btn-outline" href="{REPO_GITHUB_BASE}/consultas/{esc(item['arquivo'])}" target="_blank" rel="noopener noreferrer">Ver no GitHub ↗</a>
          </p>
          <pre class="code-box">{esc(item['sparql'])}</pre>
          <p class="note"><strong>Resultado obtido ({len(item['rows'])} registro(s)):</strong></p>
          <div style="overflow-x:auto;">
            <table class="data-table">
              <thead><tr>{headers}</tr></thead>
              <tbody>{body_rows}</tbody>
            </table>
          </div>
        </div>
        """)

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Visualizador de Ontologia OWL/Turtle, Taxonomia SKOS, Dados RDF e Consultas SPARQL — {esc(proj['titulo'])}.">
  <title>Ontologia, RDF &amp; SPARQL | {esc(proj['titulo'])}</title>
  <link rel="stylesheet" href="estilos.css">
  <script src="portal.js" defer></script>
</head>
<body data-default-semantic="true">
{header}

  <main id="conteudo-principal" tabindex="-1">
    <section class="card">
      <p class="eyebrow">Artefatos Legíveis por Máquina &amp; Evidências SPARQL</p>
      <h1>Ontologia OWL, SKOS, Dados RDF e Consultas</h1>
      <p>
        Arquivos <code>.ttl</code> e <code>.owl</code> são serializações formais de grafos semânticos ({triples_count} triplas no grafo unificado). Abaixo estão os arquivos completos publicados pelo portal e os resultados das 6 perguntas de competência.
      </p>
      <p>
        <a class="btn-outline" href="index.html">← Voltar ao Portal Operacional</a>
        <a class="btn-outline" href="#ontologia-ttl">Ontologia (Turtle)</a>
        <a class="btn-outline" href="#ontologia-owl">Ontologia (RDF/XML)</a>
        <a class="btn-outline" href="#skos-ttl">Taxonomia SKOS</a>
        <a class="btn-outline" href="#dados-ttl">Dados RDF</a>
        <a class="btn-outline" href="#consultas-sparql">6 Consultas SPARQL</a>
      </p>
    </section>

    <section class="card" id="ontologia-ttl">
      <h2>1. Ontologia de Aplicação — Serialização Turtle (<code>ontologia/ontologia.ttl</code>)</h2>
      <p>
        <a class="btn-outline" href="ontologia/ontologia.ttl">Abrir arquivo bruto (.ttl)</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/ontologia/ontologia.ttl" target="_blank" rel="noopener noreferrer">Ver no GitHub ↗</a>
      </p>
      <pre class="code-box">{esc(ont_ttl_txt)}</pre>
    </section>

    <section class="card" id="ontologia-owl">
      <h2>2. Ontologia de Aplicação — Serialização RDF/XML (<code>ontologia/ontologia.owl</code>)</h2>
      <p class="note">Gerado automaticamente a partir de <code>ontologia.ttl</code> em formato RDF/XML padrão.</p>
      <p>
        <a class="btn-outline" href="ontologia/ontologia.owl">Abrir arquivo bruto (.owl)</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/ontologia/ontologia.owl" target="_blank" rel="noopener noreferrer">Ver no GitHub ↗</a>
      </p>
      <pre class="code-box">{esc(ont_owl_txt)}</pre>
    </section>

    <section class="card" id="skos-ttl">
      <h2>3. Taxonomia Facetada e Vocabulário Controlado SKOS (<code>ontologia/taxonomia_pessoas.ttl</code>)</h2>
      <p>
        <a class="btn-outline" href="ontologia/taxonomia_pessoas.ttl">Abrir arquivo bruto (.ttl)</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/ontologia/taxonomia_pessoas.ttl" target="_blank" rel="noopener noreferrer">Ver no GitHub ↗</a>
      </p>
      <pre class="code-box">{esc(skos_txt)}</pre>
    </section>

    <section class="card" id="dados-ttl">
      <h2>4. Grafo de Dados dos Perfis e Links LOD (<code>ontologia/dados.ttl</code>)</h2>
      <p>
        <a class="btn-outline" href="ontologia/dados.ttl">Abrir arquivo bruto (.ttl)</a>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/ontologia/dados.ttl" target="_blank" rel="noopener noreferrer">Ver no GitHub ↗</a>
      </p>
      <pre class="code-box">{esc(dados_ttl_txt)}</pre>
    </section>

    <section class="card" id="consultas-sparql">
      <h2>5. As 6 Consultas SPARQL e Resultados Validados</h2>
      <p>
        <a class="btn-outline" href="{REPO_GITHUB_BASE}/consultas/resultados/resultados_sparql.md" target="_blank" rel="noopener noreferrer">Ver relatório Markdown no GitHub ↗</a>
      </p>
      {''.join(sparql_sections)}
    </section>
  </main>

  <footer class="site-footer">
    <span>Trabalho de Web Semântica e Linked Open Data — Departamento de Computação / ICEx / UFRRJ · Atualizado em {esc(proj['data_atualizacao'])}.</span>
    <a class="btn-outline" href="index.html">← Voltar ao Portal Operacional</a>
  </footer>
</body>
</html>
"""


def render_index_html(
    data: dict[str, Any],
    sparql_results: list[dict[str, Any]],
    triples_count: int,
    lookup: dict[str, dict[str, Any]],
) -> str:
    """Gera `index.html` com visão operacional (busca, filtros, perfis, projetos, publicações) e camada semântica sob demanda."""
    proj = data["projeto"]
    header = render_site_header(proj, "index.html", triples_count=triples_count)

    docentes_count = sum(1 for p in data["perfis"] if p["tipo_perfil"] == "docente")
    discentes_count = sum(1 for p in data["perfis"] if p["tipo_perfil"] == "discente")

    # Opções do select de Departamento / Curso
    vinculo_options: list[str] = ['<option value="">Todos os departamentos e cursos</option>']
    for dep in data["departamentos"]:
        vinculo_options.append(f'<option value="{esc(dep["id"])}">{esc(dep["nome"])}</option>')
    for cur in data["cursos"]:
        vinculo_options.append(f'<option value="{esc(cur["id"])}">{esc(cur["nome"])}</option>')

    # Chips clicáveis para filtrar por Área de Conhecimento
    area_chips: list[str] = []
    for area in data["areas_conhecimento"]:
        area_chips.append(
            f'<button type="button" class="filter-chip" data-filter-area="{esc(area["id"])}" aria-pressed="false">{esc(area["nome"])}</button>'
        )

    # Cards operacionais dos perfis (com data-* para busca e filtro instantâneo)
    profile_cards: list[str] = []
    for p in data["perfis"]:
        is_docente = p["tipo_perfil"] == "docente"
        vinculo_id = p["departamento_id"] if is_docente else p["curso_id"]
        vinculo_nome = (
            lookup["departamentos"][vinculo_id]["nome"]
            if is_docente
            else lookup["cursos"][vinculo_id]["nome"]
        )
        area_ids = p.get("areas_atuacao", []) if is_docente else p.get("areas_interesse", [])
        area_names = [lookup["areas"][aid]["nome"] for aid in area_ids]
        disc_names = [lookup["disciplinas"][did]["nome"] for did in p.get("disciplinas", [])]
        proj_titles = [lookup["projetos"][pid]["titulo"] for pid in p.get("projetos", [])]
        pubs_count = sum(1 for pub in data["publicacoes"] if p["id"] in pub.get("autores", []))
        projs_count = len(p.get("projetos", []))

        search_blob = " ".join([
            p["nome"],
            p["cargo"],
            p["resumo_topo"],
            vinculo_nome,
            *area_names,
            *disc_names,
            *proj_titles,
        ])

        area_pills = "\n              ".join(
            f"<li>{esc(name)}</li>" for name in area_names[:3]
        )
        badge_cls = "badge-role" if is_docente else "badge-role is-discente"
        badge_txt = "Docente" if is_docente else "Discente"

        profile_cards.append(f"""
        <article
          class="profile-card"
          data-profile-card
          data-tipo="{esc(p['tipo_perfil'])}"
          data-vinculo="{esc(vinculo_id)}"
          data-areas="{esc(' '.join(area_ids))}"
          data-search="{esc(search_blob)}"
        >
          <div>
            <div class="card-head">
              <img class="card-avatar" src="foto-exemplo.svg" alt="Avatar de {esc(p['nome'])}" width="64" height="64">
              <div>
                <span class="{badge_cls}">{badge_txt}</span>
                <h3><a href="exemplos/perfis/{esc(p['slug'])}.html">{esc(p['nome'])}</a></h3>
                <p class="card-sub">{esc(p['cargo'])}</p>
              </div>
            </div>
            <p class="card-meta">{esc(p['resumo_topo'])} · <a href="mailto:{esc(p['email'])}">{esc(p['email'])}</a></p>
            <ul class="mini-tags" aria-label="Áreas principais">
              {area_pills}
            </ul>
            <p class="lod-uri semantic-only">{esc(proj['namespace_dados'])}{esc(p['id'])}</p>
          </div>
          <div class="card-footer-row">
            <span class="card-counts">{projs_count} projeto(s) · {pubs_count} publicação(ões)</span>
            <a class="btn" href="exemplos/perfis/{esc(p['slug'])}.html">Ver perfil completo</a>
          </div>
        </article>""")

    # Projetos de pesquisa + Grupos de pesquisa com links diretos para participantes
    proj_boxes: list[str] = []
    for pr in data["projetos_pesquisa"]:
        coord = lookup["perfis"][pr["coordenador_id"]]
        participantes = [
            p for p in data["perfis"] if pr["id"] in p.get("projetos", [])
        ]
        part_pills = "\n            ".join(
            f'<a class="person-pill" href="exemplos/perfis/{esc(p["slug"])}.html">{esc(p["nome"])}</a>'
            for p in participantes
        )
        proj_boxes.append(f"""
        <article class="entity-box">
          <p class="eyebrow">Projeto de Pesquisa</p>
          <h3>{esc(pr['titulo'])}</h3>
          <p>{esc(pr['descricao'])}</p>
          <p class="note">Coordenação: <a href="exemplos/perfis/{esc(coord['slug'])}.html">{esc(coord['nome'])}</a></p>
          <div class="people-inline">
            <span class="note">Equipe:</span>
            {part_pills}
          </div>
        </article>""")

    for grp in data["grupos_pesquisa"]:
        membros = [
            p for p in data["perfis"]
            if any(mg["grupo_id"] == grp["id"] for mg in p.get("grupos", []))
        ]
        membros_pills = "\n            ".join(
            f'<a class="person-pill" href="exemplos/perfis/{esc(p["slug"])}.html">{esc(p["nome"])}</a>'
            for p in membros
        )
        proj_boxes.append(f"""
        <article class="entity-box">
          <p class="eyebrow">Grupo de Pesquisa</p>
          <h3>{esc(grp['nome'])}</h3>
          <p>{esc(grp['descricao'])}</p>
          <div class="people-inline">
            <span class="note">Integrantes:</span>
            {membros_pills}
          </div>
        </article>""")

    # Publicações recentes ordenadas por ano descendente com autores clicáveis
    pubs_sorted = sorted(data["publicacoes"], key=lambda x: x.get("ano", 0), reverse=True)
    pub_items_html: list[str] = []
    for pub in pubs_sorted:
        autor_pills = "\n            ".join(
            f'<a class="person-pill" href="exemplos/perfis/{esc(lookup["perfis"][aid]["slug"])}.html">{esc(lookup["perfis"][aid]["nome"])}</a>'
            for aid in pub.get("autores", [])
        )
        doi_txt = f' · DOI: <code>{esc(pub["doi"])}</code>' if pub.get("doi") else ""
        ext_txt = (
            f' · <a href="{esc(pub["see_also"][0])}" target="_blank" rel="noopener noreferrer">Registro OpenAlex ↗</a>'
            if pub.get("see_also")
            else ""
        )
        pub_items_html.append(f"""
        <li class="pub-item">
          <p><span class="pub-year">{esc(pub['ano'])}</span>{esc(pub['citacao'])}{doi_txt}{ext_txt}</p>
          <div class="people-inline">
            <span class="note">Autores:</span>
            {autor_pills}
          </div>
        </li>""")

    # Bloco SPARQL (exibido apenas quando Modo Web Semântica estiver ativo)
    sparql_blocks: list[str] = []
    for item in sparql_results:
        headers = "".join(f'<th scope="col">{esc(v)}</th>' for v in item["vars"])
        body_rows = ""
        for r in item["rows"]:
            tds = "".join(f"<td><code>{esc(compact_uri(c, proj))}</code></td>" for c in r)
            body_rows += f"<tr>{tds}</tr>"
        sparql_blocks.append(f"""
        <div class="sparql-item">
          <p><strong>{item['numero']}. {esc(item['pergunta'])}</strong> (<a href="artefatos.html#consultas-sparql">ver query completa</a> · <a href="consultas/{esc(item['arquivo'])}">{esc(item['arquivo'])}</a> — {len(item['rows'])} resultado(s))</p>
          <p class="note">{md_code_to_html(item['explicacao'])}</p>
          <div style="overflow-x:auto;">
            <table class="data-table">
              <thead><tr>{headers}</tr></thead>
              <tbody>{body_rows}</tbody>
            </table>
          </div>
        </div>
        """)

    return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{esc(proj['titulo'])} — Consulte docentes, discentes, áreas de pesquisa, projetos e publicações do ICEx/UFRRJ.">
  <title>{esc(proj['titulo'])}</title>
  <link rel="stylesheet" href="estilos.css">
  <link rel="alternate" type="text/turtle" href="ontologia/dados.ttl" title="Dados RDF (Turtle)">
  <script src="portal.js" defer></script>
</head>
<body data-default-semantic="false">
{header}

  <main id="conteudo-principal" tabindex="-1">
    <section class="card hero-portal">
      <div>
        <p class="eyebrow">Instituto de Ciências Exatas (ICEx) · UFRRJ</p>
        <h1>Diretório de Perfis Acadêmicos</h1>
        <p class="lead">
          Consulte professores e estudantes, filtre por departamento, curso ou área de pesquisa e navegue diretamente pelos projetos em andamento e publicações em coautoria.
        </p>
      </div>
      <div class="hero-stats" aria-label="Resumo do diretório">
        <span class="stat-pill">{docentes_count} Docentes</span>
        <span class="stat-pill">{discentes_count} Discentes</span>
        <span class="stat-pill">{len(data['projetos_pesquisa'])} Projetos</span>
        <span class="stat-pill">{len(data['publicacoes'])} Publicações</span>
      </div>
    </section>

    <section class="card" id="perfis">
      <div class="section-head">
        <h2>Pessoas</h2>
        <button type="button" id="limpar-filtros-topo" class="btn-outline" hidden>Limpar filtros</button>
      </div>

      <div class="filter-panel" role="search" aria-label="Filtrar perfis acadêmicos">
        <div class="filter-grid">
          <div class="field-group">
            <label for="busca-perfis">Buscar por nome, disciplina, área ou projeto</label>
            <input
              id="busca-perfis"
              class="search-input"
              type="search"
              placeholder="Ex.: Ana Silva, Web Semântica, Banco de Dados..."
              autocomplete="off"
            >
          </div>
          <div class="field-group">
            <label for="filtro-vinculo">Departamento ou Curso</label>
            <select id="filtro-vinculo" class="select-input">
              {''.join(vinculo_options)}
            </select>
          </div>
        </div>

        <div class="filter-toolbar">
          <div class="chip-group" role="group" aria-label="Filtrar por vínculo">
            <span class="chip-group-label">Vínculo:</span>
            <button type="button" class="filter-chip" data-filter-tipo="todos" aria-pressed="true">Todos ({len(data['perfis'])})</button>
            <button type="button" class="filter-chip" data-filter-tipo="docente" aria-pressed="false">Docentes ({docentes_count})</button>
            <button type="button" class="filter-chip" data-filter-tipo="discente" aria-pressed="false">Discentes ({discentes_count})</button>
          </div>
        </div>

        <div class="areas-filter-bar" role="group" aria-label="Filtrar por área de conhecimento">
          <span class="chip-group-label">Áreas:</span>
          {''.join(area_chips)}
        </div>
      </div>

      <div class="results-bar">
        <p class="results-count" id="contador-perfis" aria-live="polite">Exibindo todos os {len(data['perfis'])} perfis cadastrados.</p>
        <p class="active-filter-badge" id="filtro-ativo-badge" hidden></p>
      </div>

      <div class="grid-cards" id="perfis-grid">
        {''.join(profile_cards)}
      </div>

      <div class="empty-state" id="sem-resultados" hidden>
        <p><strong>Nenhum perfil corresponde aos critérios selecionados.</strong></p>
        <p class="note">Tente limpar os filtros ou buscar por outro termo (ex.: Web Semântica, Dados Abertos, IA).</p>
        <button type="button" id="limpar-filtros" class="btn-outline">Limpar todos os filtros</button>
      </div>
    </section>

    <section class="card" id="projetos">
      <h2>Projetos e Grupos de Pesquisa</h2>
      <p class="note">Selecione qualquer participante para abrir o perfil correspondente.</p>
      <div class="two-col-grid">
        {''.join(proj_boxes)}
      </div>
    </section>

    <section class="card" id="publicacoes">
      <h2>Publicações e Trabalhos</h2>
      <p class="note">Produções acadêmicas em ordem cronológica com navegação direta para autores e coautores.</p>
      <ol class="pub-list">
        {''.join(pub_items_html)}
      </ol>
    </section>

    <section class="card semantic-only" id="secao-semantica">
      <p class="eyebrow">Modo Web Semântica &amp; Linked Open Data</p>
      <h2>Artefatos Semânticos e Perguntas de Competência (SPARQL)</h2>
      <p class="note">
        Esta seção técnica exibe os artefatos publicados em OWL 2, SKOS e RDF/Turtle ({triples_count} triplas no grafo unificado) e os resultados reais das 6 consultas SPARQL executadas pelo pipeline <code>codigo-fonte/build.py</code>.
      </p>
      <p>
        <a class="btn-outline" href="documentacao.html">Ver Diagrama &amp; Documentação</a>
        <a class="btn-outline" href="artefatos.html">Inspecionar Ontologia, RDF &amp; SPARQL</a>
        <a class="btn-outline" href="ontologia/dados.ttl">Baixar dados.ttl</a>
        <a class="btn-outline" href="ontologia/ontologia.owl">Baixar ontologia.owl</a>
      </p>
      <ul class="clean-list" style="margin-bottom:1rem;">
        <li><strong>Fonte estruturada:</strong> <code>codigo-fonte/dados_perfis.json</code> gera simultaneamente HTML, JSON-LD embutido e <code>ontologia/dados.ttl</code>.</li>
        <li><strong>Links Externos LOD:</strong> UFRRJ (<a href="http://www.wikidata.org/entity/Q7834196" target="_blank" rel="noopener noreferrer">Wikidata Q7834196</a>, <a href="http://dbpedia.org/resource/Federal_Rural_University_of_Rio_de_Janeiro" target="_blank" rel="noopener noreferrer">DBpedia</a>), áreas via <code>skos:exactMatch</code> e ORCID/Lattes via <code>rdfs:seeAlso</code>.</li>
      </ul>
      {''.join(sparql_blocks)}
    </section>
  </main>

  <footer class="site-footer">
    <span>Departamento de Computação / ICEx / UFRRJ · Licença: <a href="{esc(proj['licenca'])}" target="_blank" rel="noopener noreferrer">{esc(proj['licenca_nome'])}</a> · Atualizado em {esc(proj['data_atualizacao'])}.</span>
    <button type="button" class="btn-outline" data-enable-semantic="secao-semantica">Ativar Modo Web Semântica</button>
  </footer>
</body>
</html>
"""


def main() -> int:
    data = json.loads(DATA_JSON_PATH.read_text(encoding="utf-8"))
    proj = data["projeto"]

    lookup = {
        "instituicoes": {i["id"]: i for i in data["instituicoes"]},
        "unidades": {u["id"]: u for u in data["unidades_academicas"]},
        "departamentos": {d["id"]: d for d in data["departamentos"]},
        "cursos": {c["id"]: c for c in data["cursos"]},
        "areas": {a["id"]: a for a in data["areas_conhecimento"]},
        "disciplinas": {d["id"]: d for d in data["disciplinas"]},
        "projetos": {p["id"]: p for p in data["projetos_pesquisa"]},
        "grupos": {g["id"]: g for g in data["grupos_pesquisa"]},
        "perfis": {p["id"]: p for p in data["perfis"]},
    }

    # 1. Gerar ontologia/dados.ttl
    dados_ttl = generate_dados_ttl(data)
    DADOS_TTL_PATH.write_text(dados_ttl, encoding="utf-8")
    print(f"[OK] Gerado {DADOS_TTL_PATH.relative_to(ROOT_DIR)}")

    # 2. Gerar páginas HTML individuais dos perfis e validar cada JSON-LD
    PERFIS_DIR.mkdir(parents=True, exist_ok=True)
    for perfil in data["perfis"]:
        html_content = render_profile_html(perfil, data, lookup)
        out_file = PERFIS_DIR / f"{perfil['slug']}.html"
        out_file.write_text(html_content, encoding="utf-8")

        # Valida JSON-LD embutido com rdflib
        jsonld_obj = build_jsonld_for_profile(perfil, data, lookup)
        g_jld = rdflib.Graph()
        g_jld.parse(data=json.dumps(jsonld_obj), format="json-ld")
        print(f"[OK] Gerado {out_file.relative_to(ROOT_DIR)} (JSON-LD válido: {len(g_jld)} triplas)")

    # 3. Gerar ontologia.owl (RDF/XML) a partir de ontologia.ttl (Turtle) e validar ambos + SKOS + dados.ttl
    g_ont_ttl = rdflib.Graph().parse(str(ONTOLOGIA_TTL_PATH), format="turtle")
    g_ont_ttl.serialize(destination=str(ONTOLOGIA_OWL_PATH), format="xml", encoding="utf-8")
    print(f"[OK] Gerado {ONTOLOGIA_OWL_PATH.relative_to(ROOT_DIR)} (RDF/XML)")

    g_ont_xml = rdflib.Graph().parse(str(ONTOLOGIA_OWL_PATH), format="xml")
    print(f"[OK] Validado {ONTOLOGIA_OWL_PATH.relative_to(ROOT_DIR)} (RDF/XML): {len(g_ont_xml)} triplas")

    combined_graph = rdflib.Graph()
    for path in (ONTOLOGIA_TTL_PATH, SKOS_PATH, DADOS_TTL_PATH):
        g_part = rdflib.Graph().parse(str(path), format="turtle")
        print(f"[OK] Validado {path.relative_to(ROOT_DIR)}: {len(g_part)} triplas")
        combined_graph += g_part

    triples_count = len(combined_graph)
    print(f"[OK] Grafo unificado total: {triples_count} triplas")

    # 4. Executar as 6 consultas SPARQL
    sparql_results = run_sparql_queries(combined_graph)
    for item in sparql_results:
        count = len(item["rows"])
        print(f"[OK] {item['arquivo']} -> {count} resultado(s)")
        if count == 0:
            print(f"[ERRO] Consulta {item['arquivo']} retornou 0 resultados!", file=sys.stderr)
            return 1

    # 5. Gravar resultados_sparql.md e páginas HTML principais
    RESULTADOS_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTADOS_MD_PATH.write_text(generate_resultados_md(sparql_results, proj), encoding="utf-8")
    print(f"[OK] Gerado {RESULTADOS_MD_PATH.relative_to(ROOT_DIR)}")

    INDEX_HTML_PATH.write_text(
        render_index_html(data, sparql_results, triples_count, lookup),
        encoding="utf-8",
    )
    print(f"[OK] Gerado {INDEX_HTML_PATH.relative_to(ROOT_DIR)}")

    DOCUMENTACAO_HTML_PATH.write_text(
        render_documentacao_html(data, triples_count),
        encoding="utf-8",
    )
    print(f"[OK] Gerado {DOCUMENTACAO_HTML_PATH.relative_to(ROOT_DIR)}")

    ARTEFATOS_HTML_PATH.write_text(
        render_artefatos_html(data, sparql_results, triples_count),
        encoding="utf-8",
    )
    print(f"[OK] Gerado {ARTEFATOS_HTML_PATH.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
