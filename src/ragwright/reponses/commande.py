"""Commandes qui préparent les passages et font répondre un LLM."""

import argparse
from pathlib import Path

from ragwright.agent.juge import Jugement, juger
from ragwright.agent.juge import calculer_demande as demander_juge
from ragwright.agent.llm import (
    NOM_LLM,
    Llm,
    creer_llm,
    lire_cles,
    traiter_ensemble,
)
from ragwright.agent.reponse import ReponseDonnee, repondre
from ragwright.essais.atelier import ouvrir_atelier
from ragwright.essais.corpus import CORPUS, DOSSIER_PDF
from ragwright.mesure.catalogue import liberer_carte
from ragwright.mesure.embeddings import creer_tokeniseur, creer_vectoriseur
from ragwright.mesure.mesurer import BUDGET_PRINCIPAL
from ragwright.preparation import Etape
from ragwright.questions.site import PORT, ouvrir_site
from ragwright.reponses.accord import comparer
from ragwright.reponses.bilan import (
    REUSSIS,
    Cas,
    lister_objectifs,
    resumer,
)
from ragwright.reponses.fiches import AvisDonne, creer_site, lire_avis
from ragwright.reponses.finale import (
    ERREURS_PERMISES,
    LIMITE_OBJECTIF,
    MESURES,
    BilanFinal,
    lire_bilan,
    lister_groupes,
    mesurer_final,
    preparer_lectures_finales,
)
from ragwright.reponses.jury import (
    REPONDEURS,
    garder_actuelles,
    juger_tout,
    lire_toutes,
    trouver_reponses,
)
from ragwright.reponses.notes import CHAMPS as CHAMPS_NOTES
from ragwright.reponses.notes import (
    DOSSIER,
    LOTS,
    MODELES,
    RECHERCHES,
    Attendue,
    ReponseTiree,
    ecrire_message_juge,
    lire_tirage,
    preparer_note,
)
from ragwright.reponses.passages import (
    LIMITES,
    chercher_passages,
    enregistrer_passages,
    lire_passages,
    trouver_cache,
    trouver_fiche,
)
from ragwright.reponses.pieges import (
    CHAMPS,
    NOMBRE,
    VOULUES,
    lire_acceptes,
    lire_gardes,
    preparer_fiche,
    proposer_pieges,
    trouver_dossier,
)


def commande_passages(arguments: argparse.Namespace) -> None:
    """Refait la recherche d'un essai et garde ce que le LLM lira."""
    racine = Path.cwd()
    corpus = CORPUS[arguments.corpus]
    fiche = trouver_fiche(racine / corpus.essais, arguments.essai)
    print(f"Essai {fiche.numero} – {fiche.configuration.nom}", flush=True)
    atelier = ouvrir_atelier(racine, creer_tokeniseur(), creer_vectoriseur(), corpus)
    pieges = lire_acceptes(racine, corpus)
    lectures = chercher_passages(atelier, fiche)
    if pieges:
        lectures += chercher_passages(atelier, fiche, pieges)
    enregistrer_passages(lectures, trouver_cache(racine, corpus.nom, fiche.numero))
    print(f"\n{len(lectures) - len(pieges)} questions, et {len(pieges)} sans réponse.")
    print("Preuve entière dans les passages lus :")
    for limite in LIMITES:
        lues = sum(any(p.preuve for p in lec.passages[limite]) for lec in lectures)
        connues = fiche.resultats.trouvees.get(limite)
        essai = "" if connues is None else f" (essai {fiche.numero} : {connues})"
        print(f"  {limite} tokens : {lues}{essai}")


def _demander_accord(nom: str, quoi: str, corpus: str) -> bool:
    """Demande l'accord de la personne avant d'envoyer des passages."""
    print(
        f"\n{quoi} du corpus « {corpus} » vont être envoyés à {nom}, avec ton "
        "abonnement."
        "\nN'accepte pas si ces documents sont confidentiels."
    )
    return input("Écris oui pour accepter : ").strip().lower() == "oui"


def commande_repondre(arguments: argparse.Namespace) -> None:
    """Fait répondre un LLM. Une réponse déjà obtenue n'est pas redemandée."""
    racine = Path.cwd()
    repondeur = REPONDEURS[arguments.modele]
    limite = arguments.tokens
    lectures = lire_passages(trouver_cache(racine, arguments.corpus, arguments.essai))
    if arguments.premieres:
        lectures = lectures[: arguments.premieres]
    etape = Etape(
        trouver_reponses(racine, arguments.corpus, arguments.essai, arguments.modele),
        ReponseDonnee,
    )
    faites = garder_actuelles(etape.faits, lectures, limite)
    reste = [lecture for lecture in lectures if lecture.question not in faites]
    print(f"{repondeur.nom}, {limite} tokens lus : {len(reste)} réponses à demander")
    if reste:
        if not repondeur.local and not _demander_accord(
            repondeur.nom,
            f"Les passages de {len(reste)} questions",
            arguments.corpus,
        ):
            print("Rien n'a été envoyé.")
            return
        lire_cles(racine / ".env")
        llm = repondeur.creer()
        textes = {lecture.question: lecture.texte for lecture in reste}
        for donnee in traiter_ensemble(
            lambda lecture: repondre(llm, lecture, limite), reste, repondeur.ensemble
        ):
            etape.ajouter(donnee)
            sources = "".join(f"[{n}]" for n in donnee.cites)
            print(
                f"\n{donnee.question}  {textes[donnee.question]}"
                f"\n  → {donnee.reponse} {sources}",
                flush=True,
            )
    pieges = lire_acceptes(racine, CORPUS[arguments.corpus])
    afficher_bilan(
        list(garder_actuelles(etape.faits, lectures, limite).values()),
        {question.identifiant for question in pieges},
    )


def commande_pieges(arguments: argparse.Namespace) -> None:
    """Fait écrire des questions auxquelles le document ne répond pas."""
    racine = Path.cwd()
    corpus = CORPUS[arguments.corpus]
    if not _demander_accord(NOM_LLM, "Des extraits", corpus.nom):
        print("Rien n'a été envoyé.")
        return
    lire_cles(racine / ".env")
    llm = creer_llm()
    atelier = ouvrir_atelier(racine, creer_tokeniseur(), creer_vectoriseur(), corpus)
    gardes = proposer_pieges(
        atelier, llm, NOMBRE, lambda texte: print(texte, flush=True)
    )
    for piege in gardes:
        print(f"\n{piege.sujet.id}  {piege.question}\n  → {piege.manque}")
    print(f"\n{len(gardes)} questions sans réponse à valider")


def commande_valider_pieges(arguments: argparse.Namespace) -> None:
    """Ouvre la page où une personne valide les questions sans réponse."""
    racine = Path.cwd()
    corpus = CORPUS[arguments.corpus]
    gardes = lire_gardes(racine, corpus)
    if not gardes:
        raise ValueError(f"Lance d'abord : ragwright pieges --corpus {corpus.nom}")
    documents = {d.identifiant: d for d in corpus.lire_documents(racine)}
    chemin = trouver_dossier(racine, corpus) / "avis.jsonl"
    ouvrir_site(
        creer_site(
            "Questions sans réponse",
            CHAMPS,
            [preparer_fiche(p, documents[p.sujet.endroit.document]) for p in gardes],
            chemin,
            lambda nom: racine / DOSSIER_PDF / f"{nom}.pdf",
            arguments.port,
        )
    )
    avis = lire_avis(chemin)
    acceptees = sum(a.valeurs["avis"] == "acceptée" for a in avis.values())
    print(
        f"\nJugées : {len(avis)} sur {len(gardes)}"
        f"\nAcceptées : {acceptees}, et {len(lire_acceptes(racine, corpus))} "
        f"utilisées sur {VOULUES} voulues"
    )


def commande_noter(arguments: argparse.Namespace) -> None:
    """Ouvre la page où une personne note des réponses, sans savoir qui a répondu."""
    racine = Path.cwd()
    attendues = lire_toutes(racine)
    tirees = [t for t in lire_tirage(racine, attendues) if t.lot == arguments.lot]
    chemin = racine / DOSSIER / "notes.jsonl"
    ouvrir_site(
        creer_site(
            "Noter les réponses",
            CHAMPS_NOTES,
            [preparer_note(t, attendues[t.corpus][t.question]) for t in tirees],
            chemin,
            lambda nom: racine / DOSSIER_PDF / f"{nom}.pdf",
            arguments.port,
        )
    )
    notes = lire_avis(chemin)
    faites = sum(t.id in notes for t in tirees)
    print(f"\nNotées : {faites} sur {len(tirees)}")


def commande_juger_reponses(arguments: argparse.Namespace) -> None:
    """Fait noter par le juge les réponses déjà notées par une personne."""
    racine = Path.cwd()
    attendues = lire_toutes(racine)
    tirees = [t for t in lire_tirage(racine, attendues) if t.lot == arguments.lot]
    notes = lire_avis(racine / DOSSIER / "notes.jsonl")
    # Sinon, la personne pourrait être influencée par le juge
    if reste := sum(t.id not in notes for t in tirees):
        raise ValueError(f"Note d'abord les {reste} réponses qui restent")
    messages = {
        t.id: ecrire_message_juge(t, attendues[t.corpus][t.question]) for t in tirees
    }
    etape = Etape(racine / DOSSIER / "jugements.jsonl", Jugement)

    def garder() -> dict[str, Jugement]:
        return {
            j.id: j
            for j in etape.faits
            if j.id in messages and j.demande == demander_juge(messages[j.id])
        }

    faits = garder()
    travail = [(nom, m) for nom, m in messages.items() if nom not in faits]
    if travail:
        if not _demander_accord(
            NOM_LLM,
            f"{len(travail)} réponses et leurs sources",
            "habitation et finance",
        ):
            print("Rien n'a été envoyé.")
            return
        lire_cles(racine / ".env")
        llm = creer_llm()
        for jugement in traiter_ensemble(lambda t: juger(llm, *t), travail):
            etape.ajouter(jugement)
            print(f"  {jugement.id} notée", flush=True)
    _afficher_accord(tirees, notes, garder(), attendues, arguments.lot)


def _afficher_accord(
    tirees: list[ReponseTiree],
    notes: dict[str, AvisDonne],
    jugements: dict[str, Jugement],
    attendues: dict[str, dict[str, Attendue]],
    lot: str,
) -> None:
    """Montre les désaccords, puis le bilan."""
    for t in tirees:
        note, jugement = notes[t.id], jugements[t.id]
        personne = (note.valeurs["verdict"], note.valeurs["appuyee"])
        if personne == (jugement.verdict, jugement.appuyee):
            continue
        attendue = attendues[t.corpus][t.question]
        print(
            f"\n{t.id}  {attendue.lecture.texte}"
            f"\n  Attendu : {attendue.attendu}"
            f"\n  Réponse : {t.reponse}"
            f"\n  Toi  : {personne[0]}, appuyée {personne[1]}. {note.remarque}"
            f"\n  Juge : {jugement.verdict}, appuyée {jugement.appuyee}. "
            f"{jugement.analyse}"
        )
    for titre, groupe in (
        ("Toutes", tirees),
        ("Vraies réponses", [t for t in tirees if not t.erreur]),
        ("Réponses abîmées", [t for t in tirees if t.erreur]),
        *(
            (f"Écrites par {REPONDEURS[m].nom}", [t for t in tirees if t.modele == m])
            for m in MODELES
        ),
    ):
        a = comparer(groupe, notes, jugements)
        print(
            f"\n{titre} ({a.total})"
            f"\n  Juste ou pas juste : d'accord sur {a.meme_reussite}"
            f"\n  Exactement le même verdict : {a.meme_verdict}"
            f"\n  Mauvaises réponses repérées : {a.reperees} sur {a.mauvaises}"
            f"\n  Sources : d'accord sur {a.meme_appui}"
        )
    if lot == "verification":
        atteint = comparer(tirees, notes, jugements).atteint
        print(f"\nObjectif du juge {'atteint' if atteint else 'raté'}")


def commande_bilan_reponses(arguments: argparse.Namespace) -> None:
    """Note toutes les réponses, puis dit qui s'est trompé."""
    racine = Path.cwd()
    attendues = lire_toutes(racine)

    def creer(nombre: int) -> Llm | None:
        quoi = f"{nombre} réponses et leurs sources"
        if not _demander_accord(NOM_LLM, quoi, ", ".join(RECHERCHES)):
            return None
        lire_cles(racine / ".env")
        return creer_llm()

    limite = arguments.tokens
    for modele in arguments.modele or MODELES:
        jugees = juger_tout(racine, attendues, modele, limite, creer)
        if jugees is None:
            print("Rien n'a été envoyé.")
            return
        bilan = resumer(jugees)
        print(f"\n=== {REPONDEURS[modele].nom}, {limite} tokens lus ===")
        for jugee in jugees:
            if jugee.cas in REUSSIS and jugee.cas is not Cas.A_VERIFIER:
                continue
            attendue = attendues[jugee.corpus][jugee.donnee.question]
            analyse = f"\n  Juge : {jugee.jugement.analyse}" if jugee.jugement else ""
            print(
                f"\n{jugee.corpus} {jugee.donnee.question} – {jugee.cas}"
                f"\n  {attendue.lecture.texte}"
                f"\n  Attendu : {attendue.attendu}"
                f"\n  Réponse : {jugee.donnee.reponse}{analyse}"
            )
        print()
        for cas in Cas:
            if bilan.cas[cas]:
                print(f"{bilan.cas[cas]:4}  {cas}")
        print(
            f"\nRéponses justes : {bilan.justes} sur {bilan.questions}"
            f"\nParmi elles, appuyées par leurs sources : {bilan.appuyees}"
            f"\nTemps moyen : {bilan.secondes:.1f} s"
        )
        if limite == BUDGET_PRINCIPAL:
            for texte, atteint in lister_objectifs(bilan):
                print(f"{'Atteint' if atteint else 'Raté   '}  {texte}")


def commande_finale_reponses(arguments: argparse.Namespace) -> None:
    """Mesure les réponses une seule fois, avec les questions cachées."""
    racine = Path.cwd()
    corpus = CORPUS[arguments.corpus]
    bilan = lire_bilan(racine, corpus)
    if bilan is None:
        lister_groupes(corpus)
        print("Cette mesure utilise les questions cachées. Elle ne se refait pas.")
        if not _demander_accord(
            NOM_LLM, "Les passages trouvés et les réponses des deux LLM", corpus.nom
        ):
            print("Rien n'a été envoyé.")
            return
        lire_cles(racine / ".env")
        # Avant la recherche : un LLM absent est signalé tout de suite
        for modele in dict.fromkeys(nom for nom, _ in MESURES):
            REPONDEURS[modele].creer()
        tokeniseur, vectoriseur = creer_tokeniseur(), creer_vectoriseur()
        preparer_lectures_finales(
            racine,
            corpus,
            arguments.essai,
            lambda groupe: ouvrir_atelier(racine, tokeniseur, vectoriseur, groupe),
        )
        # La carte graphique n'a pas la place pour la recherche et Ministral
        del tokeniseur, vectoriseur
        liberer_carte()
        print("Passages prêts. Aucune question cachée ne sera affichée.", flush=True)
        bilan = mesurer_final(
            racine,
            corpus,
            arguments.essai,
            lambda modele: REPONDEURS[modele].creer(),
            creer_llm,
            lambda texte: print(texte, flush=True),
        )
    afficher_final(bilan)


def afficher_final(bilan: BilanFinal) -> None:
    """Montre les totaux de la mesure finale."""
    print(f"\nMesure finale – {bilan.corpus}, essai {bilan.essai}, {bilan.date[:16]}")
    for modele, limite in MESURES:
        lignes = [t for t in bilan.totaux if (t.modele, t.limite) == (modele, limite)]
        justes = sum(t.justes for t in lignes)
        questions = sum(t.questions for t in lignes)
        print(f"\n=== {REPONDEURS[modele].nom}, {limite} tokens lus ===")
        print(f"Réponses justes : {justes} sur {questions}")
        for t in lignes:
            sorte = "cachées" if t.groupe == "cachees" else "de travail"
            print(
                f"  Questions {sorte} : {t.justes} justes sur {t.questions}, "
                f"preuve lue {t.lues}"
                f"\n    Erreurs du LLM : {t.fausses} pas justes, {t.prudentes} trop "
                f"prudentes"
                f"\n    Erreurs de la recherche : {t.honnetes} « je ne trouve pas », "
                f"{t.inventees} inventées"
                f"\n    Parmi les justes : {t.appuyees} appuyées par leurs sources, "
                f"{t.a_verifier} sans preuve connue lue"
            )
    print(
        f"\n{'Atteint' if bilan.atteint else 'Raté'} : au maximum {ERREURS_PERMISES} "
        f"erreurs du LLM quand la preuve est lue, à {LIMITE_OBJECTIF} tokens"
    )


def afficher_bilan(donnees: list[ReponseDonnee], sans_reponse: set[str]) -> None:
    """Montre ce que le code sait déjà, sans dire si les réponses sont justes.

    Args:
        donnees: Réponses à résumer.
        sans_reponse: Identifiants des questions sans réponse.
    """
    pieges = [d for d in donnees if d.question in sans_reponse]
    lues = [d for d in donnees if d.preuve_lue]
    autres = [d for d in donnees if not d.preuve_lue and d not in pieges]
    appels = [a for d in donnees for a in d.appels]
    repond = sum(d.trouve for d in lues)
    print(
        f"\n{len(donnees)} réponses"
        f"\n  Preuve lue ({len(lues)}) : répond {repond}, ne trouve pas "
        f"{len(lues) - repond}"
        f"\n  Preuve non lue ({len(autres)}) : répond "
        f"{sum(d.trouve for d in autres)}, ne trouve pas "
        f"{sum(not d.trouve for d in autres)}"
        f"\n  Sans réponse possible ({len(pieges)}) : répond "
        f"{sum(d.trouve for d in pieges)}, ne trouve pas "
        f"{sum(not d.trouve for d in pieges)}"
        f"\n  Cite un passage avec la preuve : {sum(d.preuve_citee for d in lues)} "
        f"sur {repond}"
        f"\n  Forme refusée par le code : {sum(bool(d.probleme) for d in donnees)}"
        f"\n  {len(appels)} appels, "
        f"{sum(a.secondes for a in appels) / max(1, len(appels)):.1f} s en moyenne"
        "\n\nCes chiffres ne disent pas encore si les réponses sont justes."
    )


def ajouter_commandes(commandes: argparse._SubParsersAction) -> None:
    """Ajoute les commandes des réponses à la ligne de commande."""
    passages = commandes.add_parser(
        "passages", help="préparer ce qu'un LLM lira, avec la recherche d'un essai"
    )
    passages.set_defaults(fonction=commande_passages)

    reponses = commandes.add_parser(
        "repondre", help="faire répondre un LLM avec les passages trouvés"
    )
    reponses.add_argument("--modele", choices=list(REPONDEURS), required=True)
    reponses.add_argument(
        "--tokens", type=int, choices=LIMITES, default=BUDGET_PRINCIPAL
    )
    reponses.add_argument(
        "--premieres", type=int, default=0, help="seulement les premières questions"
    )
    reponses.set_defaults(fonction=commande_repondre)
    pieges = commandes.add_parser(
        "pieges", help="faire écrire des questions sans réponse dans les documents"
    )
    pieges.add_argument("--corpus", choices=list(CORPUS), required=True)
    pieges.set_defaults(fonction=commande_pieges)

    valider = commandes.add_parser(
        "valider-pieges", help="valider les questions sans réponse dans le navigateur"
    )
    valider.add_argument("--corpus", choices=list(CORPUS), required=True)
    valider.add_argument("--port", type=int, default=PORT)
    valider.set_defaults(fonction=commande_valider_pieges)

    noter = commandes.add_parser(
        "noter", help="noter des réponses à l'aveugle, pour vérifier ensuite le juge"
    )
    noter.add_argument("--lot", choices=list(LOTS), required=True)
    noter.add_argument("--port", type=int, default=PORT)
    noter.set_defaults(fonction=commande_noter)

    juger_reponses = commandes.add_parser(
        "juger-reponses", help="comparer les notes du juge à celles d'une personne"
    )
    juger_reponses.add_argument("--lot", choices=list(LOTS), required=True)
    juger_reponses.set_defaults(fonction=commande_juger_reponses)

    bilan = commandes.add_parser(
        "bilan-reponses", help="noter toutes les réponses et dire qui s'est trompé"
    )
    bilan.add_argument(
        "--modele", choices=list(REPONDEURS), nargs="+", help="tous par défaut"
    )
    bilan.add_argument("--tokens", type=int, choices=LIMITES, default=BUDGET_PRINCIPAL)
    bilan.set_defaults(fonction=commande_bilan_reponses)

    finale = commandes.add_parser(
        "finale-reponses",
        help="mesurer les réponses une seule fois, avec les questions cachées",
    )
    finale.set_defaults(fonction=commande_finale_reponses)

    for commande in (passages, reponses, finale):
        commande.add_argument("--corpus", choices=list(CORPUS), required=True)
        commande.add_argument(
            "--essai", type=int, required=True, help="essai dont on garde la recherche"
        )
