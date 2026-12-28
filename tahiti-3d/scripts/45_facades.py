"""Fiches de façade lues à l'oeil sur les vues de rue libres de Panoramax (CC BY-SA 4.0) : boulevard Pomare, avenue du Prince Hinoi et Pirae
le 13 octobre 2019 ; front de mer est, avenue Pomare V et cours de l'Union sacrée le 12 janvier 2025.

Pour chaque immeuble reconnu : nombre de niveaux, type de façade, couleur des murs et couleur secondaire. Mal vu, trop loin ou douteux, un immeuble
n'a pas de fiche : il garde une façade tirée au sort (33_batiments.py). Aucun pixel des photos n'entre dans la maquette.

  python scripts/45_facades.py              réécrit data/produits/facades.json et docs/rapports/facades.json
  python scripts/45_facades.py telecharger  les 930 vues, dans data/brut/panoramax
  python scripts/45_facades.py planches     une vue redressée par immeuble, la mieux placée, pour lire ou relire les fiches
  python scripts/45_facades.py comparer     photo et maquette côte à côte, après 62_controle_unreal.py --vues
"""
import csv
import json
import sys
import zlib

import numpy as np

from commun import BRUT, PRODUITS, RACINE

STYLES = {"sort": 0, "fenetres": 1, "muret": 2, "barreaux": 3, "bandeaux": 4, "verre": 5, "aveugle": 6, "bardage": 7, "cuve": 8}
# id_bati : niveaux (None : déduits de la hauteur), type, murs, couleur secondaire (fond de loggia, ou un bandeau sur deux) ; couleurs telles que vues, en sRVB
FICHES = {
    "BD67364": (6, "verre", "8E939A", "2A4560"),        # bureaux de verre bleu
    "BD117680": (7, "muret", "A99E92", "A8583F"),       # taupe et terre cuite
    "BD41566": (6, "barreaux", "A58F83", "7A6A60"),
    "BD118652": (5, "bandeaux", "A9AAAE", "C4C6C8"),    # clinique Paofai
    "BD59207": (5, "muret", "BDBAB5", "B0ADA8"),
    "BD46863": (7, "barreaux", "6E625A", "4E4640"),
    "BD83144": (1, "aveugle", "CDA99A", "CDA99A"),      # temple Siloama : baies modelées dans 80_monuments.py
    "BD56936": (5, "bandeaux", "B3A99D", "9FA3A6"),
    "BD103154": (6, "muret", "A89F9B", "8C8480"),
    "BD69093": (3, "bardage", "A39B90", "A39B90"),
    "BD84878": (2, "barreaux", "E0C690", "D8B97E"),     # maison coloniale jaune
    "BD59546": (4, "fenetres", "DEE0D8", "DEE0D8"),
    "BD57925": (5, "bandeaux", "DDA85E", "DDA85E"),     # le rouge brique est dans PIGNONS
    "BD63455": (5, "bandeaux", "DB5A38", "4A4C50"),     # orange et gris anthracite
    "BD71676": (3, "bandeaux", "D8D6D2", "BC3F48"),
    "BD42345": (2, "fenetres", "9A8F7C", "9A8F7C"),     # Marine nationale
    "BD100457": (2, "bandeaux", "A8A9A6", "66727F"),
    # Quatre monuments dont les baies sont modelées dans 86_monuments_2.py : derrière, un mur sans fenêtre
    "BD94907": (8, "aveugle", "CEC5B4", "CEC5B4"),      # Poste centrale
    "BD98678": (3, "aveugle", "C9BEA4", "C9BEA4"),      # gare maritime
    "BD67442": (2, "aveugle", "D4CBBD", "D4CBBD"),      # Assemblée
    "BD62151": (2, "aveugle", "D8C8A7", "D8C8A7"),      # Présidence
    "BD60085": (6, "barreaux", "DAD4CA", "B9A58C"),     # Fare Tony
    "BD120943": (5, "muret", "DCDDDB", "DCDDDB"),       # Centre Vaima, hors des façades modelées
    "BD31912": (7, "muret", "D59C86", "D6C68C"),        # rose, jaune et gris
    "BD55019": (4, "fenetres", "D5C8BB", "D5C8BB"),
    "BD74387": (3, "barreaux", "DAD8D4", "DAD8D4"),
    "BD63051": (3, "bandeaux", "CDC8C2", "B0454C"),
    "BD126940": (3, "muret", "E0DACB", "DDD0B8"),
    "BD102811": (4, "barreaux", "BDBAB2", "8E9A90"),
    "BD109920": (6, "fenetres", "DAD8D2", "DAD8D2"),
    "BD40227": (4, "fenetres", "D5C9AA", "D5C9AA"),
    "BD87889": (None, "barreaux", "5FA58F", "CFD4CF"),  # vert d'eau
    "BD68938": (5, "muret", "DEDAD2", "C4BFB7"),
    "BD42742": (3, "fenetres", "B58F84", "B58F84"),
    "BD64914": (None, "bandeaux", "B9BCBB", "7E93A0"),
    "BD49866": (5, "muret", "D6D2CA", "3F6E96"),        # Tahiti Nui hôtel
    "BD53681": (3, "bandeaux", "CDD2D4", "CDD2D4"),
    "BD41379": (5, "barreaux", "D6D2CC", "B9B4AC"),
    "BD118442": (3, "bandeaux", "A89C8C", "7A6450"),
    "BD63393": (2, "bandeaux", "D2CEC6", "D2CEC6"),
    "BD51704": (7, "fenetres", "CFCCC6", "CFCCC6"),
    "BD66758": (4, "bandeaux", "A5A7A8", "8A8C8E"),
    "BD75046": (6, "muret", "D3C6B4", "C4B7A5"),
    "BD127089": (4, "muret", "DDB09A", "DDB09A"),       # rose saumon
    "BD68787": (2, "fenetres", "CFC9BD", "CFC9BD"),
    "BD35098": (2, "bandeaux", "D8D2CC", "D8D2CC"),
    "BD113300": (2, "fenetres", "DDDCD8", "DDDCD8"),
    "BD94991": (3, "bandeaux", "D8D6D2", "2F5FA8"),     # bandeau bleu
    "BD64734": (4, "bandeaux", "B8B4A8", "4C5358"),
    "BD91386": (3, "bandeaux", "B98F78", "B98F78"),
    "BD97903": (3, "muret", "D8D5CE", "9FA79C"),
    "BD120087": (3, "bandeaux", "D6D4C6", "6F9A5E"),    # allèges vertes
    "BD74504": (5, "barreaux", "B58670", "A87A66"),
    "BD104169": (4, "verre", "D8D8D6", "33424F"),
    "BD77061": (3, "bandeaux", "7F93A6", "6F8BA6"),
    "BD118390": (None, "bandeaux", "D8DADB", "C9CCCE"),
    "BD106012": (2, "bandeaux", "C9CCCB", "B03A46"),
    # Boulevard Pomare, centre, avenue du Prince Hinoi et Pirae, 2019
    "BD60418": (4, "bandeaux", "E9E6E0", "E9E6E0"),
    "BD69830": (6, "muret", "DEC08E", "6E5A45"),        # ocre, fonds sombres
    "BD49266": (1, "aveugle", "DDDCDA", "DDDCDA"),      # kiosque du front de mer
    "BD33252": (2, "bandeaux", "D2AE90", "E4DFD8"),     # beige rosé
    "BD96862": (None, "barreaux", "8A7A72", "5A4A44"),  # taupe, plusieurs hauteurs
    "BD61606": (7, "bandeaux", "DCDAD3", "C08680"),     # blanc et vieux rose
    "BD67640": (4, "bandeaux", "E6E2DC", "E6E2DC"),
    "BD60598": (1, "fenetres", "3E4040", "A0A39D"),     # anthracite
    "BD55066": (None, "bardage", "2A6B56", "8A8A88"),   # tôle verte
    "BD77823": (1, "fenetres", "C4BFB9", "C4BFB9"),
    "BD113676": (2, "fenetres", "DEDCD8", "DEDCD8"),
    "BD49167": (1, "fenetres", "C6C1C0", "C6C1C0"),
    "BD68673": (1, "bandeaux", "90795F", "90795F"),     # halle d'exposition, tôle bronze au-dessus des vitrines
    "BD100970": (1, "fenetres", "CFC6BA", "CFC6BA"),
    "BD58234": (3, "bandeaux", "B0645F", "D2C9C0"),     # rouge et blanc ; trois niveaux sur l'aile de 10,6 m, plus où le mur monte
    "BD51341": (None, "bardage", "9EA3A6", "9EA3A6"),   # halle de tôle grise
    "BD127344": (1, "fenetres", "B8AC9A", "B8AC9A"),
    "BD36973": (None, "muret", "D9D6D4", "6D859E"),     # tour blanche, verre bleu
    "BD86492": (2, "bandeaux", "DAD8D2", "D0525F"),     # blanc, bandeau rouge
    "BD126700": (1, "bandeaux", "7A9C34", "7A9C34"),    # marché de Pirae
    "BD39756": (3, "muret", "CDB888", "8A7A5C"),        # poste de Pirae
    "BD111080": (3, "bandeaux", "C8C8C0", "7C7F80"),
    "BD109177": (1, "aveugle", "C2AD98", "C2AD98"),     # bardeaux beiges, avec les deux suivants
    "BD43583": (1, "aveugle", "C1B09F", "C1B09F"),
    "BD104837": (1, "aveugle", "BEA893", "BEA893"),
    "BD77839": (3, "bandeaux", "DED9CF", "96796A"),     # lycée, volets bruns
    "BD92273": (2, "barreaux", "E3DDD6", "6A5648"),     # lycée
    # Front de mer est, avenue Pomare V et cours de l'Union sacrée, 2025
    "BD80672": (4, "fenetres", "C5BBA4", "1C3C5E"),     # centrale électrique
    "BD58945": (2, "bandeaux", "C8C3BA", "B0705C"),     # temple, blanc et terre cuite
    "BD45593": (1, "bandeaux", "CDD0C7", "CDD0C7"),
    "BD115866": (2, "bandeaux", "C6C6C0", "C6C6C0"),
    "BD95597": (5, "barreaux", "A4978A", "534A3D"),
    "BD106286": (3, "bandeaux", "97B6CA", "CE7C6F"),    # bleu et orange
    "BD72875": (2, "bandeaux", "C0BEAA", "C0BEAA"),
    "BD94804": (4, "bandeaux", "C9C2B4", "A76E4D"),
    "BD56859": (3, "fenetres", "9C9488", "594845"),
    "BD116020": (4, "barreaux", "BFB7A9", "7A4A40"),
    "BD65505": (3, "barreaux", "C6C9C3", "B5C2B9"),
    "BD38355": (None, "barreaux", "D0D0C4", "999195"),  # blanc et mauve, plusieurs hauteurs
    "BD37958": (3, "verre", "4A3B30", "5C5A48"),
    # Est de la rue du Général de Gaulle jusqu'à Pirae, 2019 et 2025 : relecture du 26/12/2026
    "BD122468": (1, "bandeaux", "E2D6BE", "E2D6BE"),    # hall d'exposition vitré sous un grand bandeau
    "BD74798": (1, "aveugle", "BAB9B5", "BAB9B5"),      # deux pavillons, bardage horizontal blanc, petites grilles hautes
    "BD64922": (2, "fenetres", "E2E1D3", "E2E1D3"),     # maison blanc cassé, rive brune
    "BD38099": (2, "bandeaux", "D5D4C9", "D5D4C9"),     # école ; mur mesuré entre les ombres d'un arbre
    "BD37724": (1, "fenetres", "E2D6D0", "561D23"),     # volets rouge foncé
    "BD52284": (1, "fenetres", "E0D6B8", "E0D6B8"),     # salle basse sous un grand toit clair ; couleur prise à l'ombre
    "BD42681": (1, "fenetres", "B5B6AA", "B5B6AA"),     # maison à clins clairs
    "BD37599": (1, "bandeaux", "D6D6E2", "D6D6E2"),     # boutique de station ; le contour contient aussi l'auvent des pompes ; couleur prise à l'ombre
    "BD60249": (1, "fenetres", "BEB5A1", "BEB5A1"),     # bâtiment bas à toit débordant ; couleur prise à l'ombre
    "BD40682": (2, "bandeaux", "A4A19F", "A4A19F"),     # devant blanc vitré en haut ; le long côté est un pignon ; couleur prise en soleil rasant
    "BD57483": (2, "fenetres", "E2E0D0", "E2E0D0"),     # maison blanche à petites ouvertures
    "BD101317": (None, "muret", "C7C6BC", "C7C6BC"),    # terrasses à garde-corps pleins sous un auvent clair
    "BD60393": (1, "fenetres", "BAAAA4", "BAAAA4"),     # rose pâle, toit vert
    "BD31541": (1, "aveugle", "D8D5CD", "D8D5CD"),      # local blanc derrière la station
    "BD122215": (1, "aveugle", "E2D2B5", "E2D2B5"),     # temple jaune pâle ; aveugle faute de style à baies hautes, évite des vitrines au rez-de-chaussée
    "BD94526": (1, "aveugle", "E2D6AE", "E2D6AE"),      # local technique de 6 m2 au bord de l'avenue
    "BD105628": (1, "fenetres", "90878A", "90878A"),    # MOINS SÛR : couleur prise à contre-jour, et le contour couvre aussi des baraques
    # Boulevard Pomare et Paofai, 2019
    "BD89259": (4, "fenetres", "E8E5DC", "CDA097"),     # blanc, moitié ouest saumon ; 4 donne 3 niveaux sur le mur de 10 m
    "BD64933": (4, "fenetres", "C79984", "C79984"),     # terre cuite, cadres blancs ; bas caché
    "BD85946": (1, "fenetres", "DACFA6", "DACFA6"),     # petite boutique au toit rouge ; mur jaune crème au soleil
    "BD80581": (1, "aveugle", "C1B5AC", "C1B5AC"),      # mur blanc à motifs noirs peints ; même bâtiment que le suivant
    "BD63138": (1, "aveugle", "C1B5AC", "C1B5AC"),
    "BD129399": (None, "aveugle", "5C4839", "5C4839"),  # maison de la culture : pierre noire, sans fenêtre côté rue
    "BD85301": (None, "bardage", "67686A", "67686A"),   # salle de sport : tôle grise, vue en lumière rasante
    "BD117658": (1, "aveugle", "EEE9C9", "EEE9C9"),     # piscine, bout sud ; à l'écart du mur bleu de BD33252
    "BD103363": (1, "aveugle", "DDDCDA", "DDDCDA"),     # jumeau de BD49266, vu à l'ombre : sa couleur
    # Entrée ouest et Tipaerui, 2019
    "BD87738": (2, "fenetres", "E4E3CE", "E4E3CE"),     # école, crème surexposé, ramené de même ; bandes brunes aux angles
    "BD36577": (2, "muret", "EBE8D7", "EBE8D7"),        # école, coursive blanche
    "BD35672": (2, "fenetres", "E6E8DE", "E6E8DE"),     # blanc surexposé, ramené au niveau des blancs déjà en fiche ; toit de tôle blanche
    "BD115713": (3, "muret", "DAC2AE", "DAC2AE"),       # sur la falaise ; couleur du pignon ouest, seul mur au soleil
    # Cours de l'Union sacrée et avenue Pomare V, 2019 et 2025
    "BD119257": (2, "fenetres", "B39462", "B39462"),    # jaune ocre, toit brun rouge
    "BD52371": (1, "bardage", "8D1929", "8D1929"),      # lames rouges à l'ombre, d'après le blanc de l'enseigne du même plan
    "BD85885": (None, "bandeaux", "C3B8A1", "C3B8A1"),  # crème, C0BEB4 mesuré sur une autre photo ; fenêtres en bande en haut
    "BD113064": (1, "fenetres", "6C6554", "6C6554"),    # parpaing brun gris
}
# Un mur d'une autre nature que la façade : id_bati, cap vers lequel il regarde (degrés), type, couleur
PIGNONS = [("BD57925", 226, "aveugle", "E6E8DE"),                                            # pignon blanc au-dessus de la clôture
           ("BD33252", 78, "aveugle", "5CA6B4"), ("BD67640", 329, "aveugle", "C9AA94"), ("BD86492", 198, "aveugle", "DAD8D2"),
           ("BD77839", 330, "aveugle", "DED9CF"), ("BD92273", 255, "aveugle", "E3DDD6"), ("BD115866", 253, "aveugle", "DCD7C4"),
           ("BD106286", 242, "bardage", "A29C82"),
           ("BD122468", 268, "aveugle", "E2D6BE"), ("BD40682", 153, "aveugle", "BEB9AA"), ("BD101317", 240, "aveugle", "E2DFD2"),
           ("BD53681", 250, "bardage", "A8B88B"), ("BD42742", 68, "aveugle", "97968F"),
           ("BD65701", 253, "aveugle", "F3F4E3"), ("BD65701", 168, "bardage", "6C828F"), ("BD55889", 327, "aveugle", "BD9898"),       # un seul côté vu : pas de fiche
           ("BD54304", 325, "bandeaux", "AB9178"), ("BD87738", 290, "aveugle", "E4E3CE"), ("BD103154", 242, "aveugle", "E6E8DE"),
           ("BD117680", 248, "aveugle", "E6E8DE"), ("BD57925", 46, "aveugle", "B5604A"), ("BD87889", 268, "aveugle", "A9AFB2"), ("BD85885", 255, "aveugle", "C3B8A1")]
# Rez-de-chaussée d'un immeuble, là où il a été vu ; ailleurs, vitrines et rideaux de fer au hasard. « etages » : comme au-dessus ; « ouvert » : poteaux et creux derrière
RDC = {
    "commerce": "BD85946 BD119257 BD41566 BD59207 BD55019 BD63051 BD102811 BD109920 BD31912 BD96862 BD60418 BD95597".split(),
    "rideau": "BD113064 BD40227 BD100457 BD74387 BD61606 BD115866 BD106286".split(),
    "etages": "BD104837 BD109177 BD113300 BD127344 BD38099 BD49866 BD57483 BD64922 BD77839 BD92273 BD97903 BD89259 BD80581 BD63138 BD87738 BD103363"
        " BD129399 BD117658 OSMda656947baf04c8f864bc7fde19f246d_0".split(),
    "ouvert": "BD85301 BD36577 BD52371 BD118652 BD56936 BD126940 BD103154 BD57925 BD117680 BD87889 BD68938 BD80672".split(),
}
# État des murs vu sur les photos : 0 neuf, 1 très abîmé. Ailleurs, au hasard
AGES = {
    0.1: "BD61606".split(),
    0.2: "BD104169 BD104837 BD106012 BD109177 BD113300 BD120087 BD122215 BD122468 BD127344 BD31541 BD37599 BD42681 BD49866 BD53681 BD57483 BD64922"
        " BD66758 BD68673 BD74798 BD77061 BD94526".split(),
    0.25: "BD103154 BD103363 BD106286 BD115713 BD126940 BD129399 BD35672 BD60418 BD69830 BD74387 BD80581 BD87738 BD89259"
        " OSMda656947baf04c8f864bc7fde19f246d_0".split(),
    0.4: "BD105628 BD111080 BD118390 BD37724 BD38355 BD39756 BD40682 BD52284 BD56859 BD58234 BD60393 BD64734 BD65505 BD74504 BD77839 BD92273 BD94991"
        " BD97903".split(),
    0.45: "BD41379".split(),
    0.55: "BD102811 BD117680 BD119257 BD31912 BD40227 BD52371 BD59207 BD80672 BD85301 BD85885 BD95597 BD96862".split(),
    0.6: "BD41566".split(),
    0.65: "BD101317 BD37958 BD42742 BD60249 BD63393 BD68787 BD91386".split(),
    0.8: "BD113064 BD115866".split(),
    0.85: "BD64914".split(),
    0.95: "BD118442".split(),
}
# Parement et soubassement vus sur les photos : revêtement du mur, hauteur du soubassement (m, à l'oeil ; 0 : aucun) et sa couleur en sRVB
PAREMENTS = {"lisse": 0, "clins": 1, "panneaux": 2, "parpaings": 3, "planches": 4, "joints": 5}
PIEDS = {
    "BD74798": ("clins", 0, "BAB9B5"),
    "BD118442": ("clins", 0, "A89C8C"),
    "BD127344": ("clins", .45, "4A443E"),
    "BD60598": ("panneaux", 0, "3E4040"),
    "BD63393": ("panneaux", 0, "D2CEC6"),
    "BD68787": ("panneaux", 0, "CFC9BD"),
    "BD87889": ("joints", 0, "5FA58F"),
    "BD96862": ("lisse", .90, "4A352C"),                               # brun foncé jusqu'à l'appui des fenêtres
    "BD40227": ("lisse", .45, "7E7D79"),
    "BD64914": ("lisse", .85, "D8D8D4"),                               # blanc sous les fenêtres
    "BD64734": ("lisse", .60, "4A4B4C"),
    "BD105628": ("lisse", .60, "7E3B2E"),
    "OSMda656947baf04c8f864bc7fde19f246d_0": ("lisse", .50, "A9C2A4"),
}
# Bâtiment qui n'est que dans la base OpenStreetMap : ici, son numéro et ce que la photo montre, rien de cette base
FICHES_OSM = {"OSMda656947baf04c8f864bc7fde19f246d_0": (5, "muret", "D3C7B2", "DEC6B2")}   # 148 m de long ; socle vert pâle
# Ouvrages ronds sans photo, reconnus par 33_batiments.py à leur contour et à leur catégorie : le type et la couleur sont déduits, pas lus
OUVRAGES = {"cuve": (None, "cuve", "D8D9D4", "D8D9D4"),             # cuve du port : tôle claire
            "reservoir": (None, "aveugle", "B9B5AA", "B9B5AA")}     # réservoir d'eau potable : béton
VUES = BRUT / "panoramax"
# Appareil des vues de 2019, mesuré sur la passerelle du boulevard (altitudes laser, six photos de 27 à 77 m) : hauteur au-dessus de la rue (m), cap de l'appareil
# par rapport à la voiture, tangage, roulis (degrés), avance de la position notée (m). Le soleil visible sur 319 photos donne le même tangage à 0,1° près.
OEIL, CAP, TANGAGE, ROULIS, AVANCE = 2.3, -7., 1.9, .8, 1.5


def lineaire(h):
    v = np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)]) / 255
    return np.where(v < .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4).round(3).tolist()


def ecrire():
    """L'ordre donne le numéro de la fiche (1 à 255), que 33_batiments.py écrit dans le canal teinte des murs et que ue/bati.py relit."""
    fiches = FICHES | FICHES_OSM | OUVRAGES
    rdc, ages = ({i: k for k, l in d.items() for i in l} for d in (RDC, AGES))
    assert set(rdc) | set(ages) <= set(fiches)
    # État non vu : tiré comme dans la matière pour un bâtiment sans fiche, mais d'après l'immeuble et non la fiche, pour que le pignon ressemble à sa façade
    age = lambda i: ages.get(i, round(min(.04 + 1.05 * ((zlib.crc32(i.encode()) % 256 / 255 * 311.7 + .17) % 1) ** 2.2, 1.), 3))
    assert len(fiches) + len(PIGNONS) < 256 and set(PIEDS) <= set(fiches)

    def pied(i, murs):
        """Parement et soubassement : vus, sinon tirés d'après l'immeuble, pour que pignon et façade se suivent à l'angle. Couleur, puis code relu par ue/bati.py."""
        code = lambda p, h, carreaux=0: PAREMENTS[p] + 8 * carreaux + 16 * round(h / .05)
        if i in PIEDS:
            p, h, c = PIEDS[i]
            return [*lineaire(c), code(p, h)]
        a, b, c, d = (zlib.crc32(f"{i} pied {k}".encode()) / 2 ** 32 for k in range(4))
        ton = [round(.52 * v, 3) for v in lineaire(murs)] if c < .4 else [(.17, .17, .165), (.30, .295, .28), (.155, .095, .065), (.24, .085, .055), (.085, .15, .11), (.12, .165, .20)][int((c - .4) / .6 * 6)]
        return [*ton, code("joints" if a < .35 else "lisse", 0 if b < .25 else .2 + .35 * d if b < .74 else .85 if b < .9 else .6, int(b >= .9))]
    t = [{"id_bati": i, "etages": n, "style": STYLES[s], "rdc": [None, *RDC].index(rdc.get(i)), "age": age(i), "murs": lineaire(m), "second": lineaire(d)} for i, (n, s, m, d) in fiches.items()]
    t += [{"id_bati": i, "cap": c, "etages": None, "style": STYLES[s], "age": age(i), "murs": lineaire(m), "second": lineaire(m)} for i, c, s, m in PIGNONS]
    f, texte = PRODUITS / "facades.json", json.dumps(t, indent=1)
    if not f.exists() or f.read_text(encoding="utf-8") != texte:               # une date qui bouge obligerait à refaire les murs (33), puis 87 et 93
        f.write_text(texte, encoding="utf-8")
    # Rang pour rang avec facades.json ; seule la matière des murs le lit
    (PRODUITS / "facades_pieds.json").write_text(json.dumps([pied(i, m) for i, (_, _, m, _) in fiches.items()] + [pied(i, fiches.get(i, (0, 0, m))[2]) for i, _, _, m in PIGNONS]), encoding="utf-8")
    r = {"source": "Panoramax, CC BY-SA 4.0, vues de « motocultrice », 13/10/2019, et de « MakwaWes », 12/01/2025", "lecture": "à l'oeil", "fiches": len(FICHES | FICHES_OSM), "pignons": len(PIGNONS),
         "rez_de_chaussee_vus": len(rdc), "etats_vus": len(ages), "pieds_vus": len(PIEDS)}
    (RACINE / "docs/rapports/facades.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(r)


def telecharger():
    """Les vues de rue de refs/index.csv, en 2 048 pixels de large : une référence pour l'œil, jamais une texture."""
    import time
    import requests
    VUES.mkdir(parents=True, exist_ok=True)
    noms = [x["url"].split("pic=")[1][:36] for x in csv.DictReader(open(RACINE / "refs/index.csv", encoding="utf-8")) if x["source"] == "Panoramax"]
    for i in noms:
        f = VUES / f"{i}_sd.jpg"
        if not f.exists():
            r = requests.get(f"https://api.panoramax.xyz/api/pictures/{i}/sd.jpg", headers={"User-Agent": "photo-inventory/1.0"}, timeout=60)
            if r.ok:
                f.write_bytes(r.content)
            time.sleep(.3)
    print(sum((VUES / f"{i}_sd.jpg").exists() for i in noms), "vues sur", len(noms))


def vues():
    from pyproj import Transformer
    versT, r = Transformer.from_crs(4326, 3297, always_xy=True), []
    for x in csv.DictReader(open(RACINE / "refs/index.csv", encoding="utf-8")):
        if x["source"] == "Panoramax" and x["champ"] == "360.0":
            f = VUES / f"{x['url'].split('pic=')[1][:36]}_sd.jpg"
            if f.exists():
                a = np.radians(float(x["direction"]))
                r.append({"fichier": f, "p": np.array(versT.transform(float(x["lon"]), float(x["lat"]))) - AVANCE * np.array([np.sin(a), np.cos(a)]),
                          "cap": float(x["direction"]) + CAP})
    return r


def redresser(fichier, cap, azimut, site, champ, L=640, H=400):
    from PIL import Image
    from scipy.ndimage import map_coordinates
    im = np.asarray(Image.open(fichier).convert("RGB"))
    h, l, _ = im.shape
    k, t = np.tan(np.radians(champ / 2)), np.radians(site)
    X, Y = np.meshgrid(np.linspace(-k, k, L), np.linspace(k * H / L, -k * H / L, H))
    y, z = Y * np.cos(t) + np.sin(t), np.cos(t) - Y * np.sin(t)
    a, s, r = np.radians(azimut - cap), np.radians(TANGAGE), np.radians(ROULIS)          # du monde à l'appareil : cap, tangage, roulis
    X, z = X * np.cos(a) + z * np.sin(a), z * np.cos(a) - X * np.sin(a)
    z, y = z * np.cos(s) + y * np.sin(s), y * np.cos(s) - z * np.sin(s)
    X, y = X * np.cos(r) - y * np.sin(r), y * np.cos(r) + X * np.sin(r)
    u = ((np.degrees(np.arctan2(X, z)) + 180) % 360) / 360 * l
    v = h / 2 - np.degrees(np.arctan2(y, np.hypot(X, z))) / 180 * h
    return Image.fromarray(np.stack([map_coordinates(im[..., c], [v, u], order=1, mode="grid-wrap") for c in range(3)], -1))


def comparer():
    """Photo libre à gauche, maquette à droite, pour les vues « photo_ » de docs/vues.json ; puis la clarté des deux, hors du ciel."""
    from PIL import Image, ImageDraw
    prises = PRODUITS / "unreal" / "vues"                 # rangées dans l'ordre où 62_controle_unreal.py les a prises
    toutes = json.loads((prises / "vues.json").read_text(encoding="utf-8"))
    v, images, bilan = vues(), [], []
    for i, x in enumerate(toutes):
        m = prises / f"vue_{i}.png"
        if not x["nom"].startswith("photo_") or not m.exists():
            continue
        a, b = np.array(x["oeil"]), np.array(x["cible"])
        p = min(v, key=lambda y: np.hypot(*(y["p"] - a[:2])))
        d = b - a
        g = redresser(p["fichier"], p["cap"], np.degrees(np.arctan2(d[0], d[1])), np.degrees(np.arctan2(d[2], np.hypot(*d[:2]))), 70, 960, 540)
        m = Image.open(m).convert("RGB").resize((960, 540), Image.LANCZOS)
        page = Image.new("RGB", (1920, 540))
        page.paste(g, (0, 0)), page.paste(m, (960, 0))
        ImageDraw.Draw(page).text((6, 4), x["nom"], fill=(255, 255, 0))
        images.append(page)
        q = [np.percentile(np.asarray(im)[270:].astype("f4") @ (.2126, .7152, .0722), (10, 25, 50, 75, 90)).round().astype(int).tolist() for im in (g, m)]
        # Face au soleil de l'après-midi, le voile de l'objectif éclaircit les ombres de la photo : à ne pas prendre pour réglage
        bilan.append((x["nom"], *q, "contre-jour" if d[0] < -.2 * np.hypot(*d[:2]) else ""))
    (PRODUITS / "facades").mkdir(exist_ok=True)
    for n in range(0, len(images), 4):
        page = Image.new("RGB", (1920, 540 * len(images[n:n + 4])))
        for k, im in enumerate(images[n:n + 4]):
            page.paste(im, (0, 540 * k))
        page.save(PRODUITS / "facades" / f"comparer_{n // 4}.jpg", quality=88)
    for l in bilan:
        print(*l)
    franc = np.array([l[1:3] for l in bilan if not l[3]])
    if len(franc):
        print("moyenne hors contre-jour, photo puis maquette :", *franc.mean(0).round().astype(int).tolist())


def planches():
    import geopandas as gpd
    import shapely
    from PIL import Image, ImageDraw, ImageFont
    b = gpd.read_file(PRODUITS / "batiments.gpkg")
    arbre, geo = shapely.STRtree(b.geometry.values), b.geometry.values
    best = {}
    for v in vues():
        for i in arbre.query(shapely.Point(v["p"]).buffer(60)):
            if b.hauteur_toit[i] < 4 or geo[i].area < 60:
                continue
            q = shapely.get_coordinates(shapely.segmentize(geo[i].boundary, 3))
            d = q - v["p"]
            D = np.hypot(*d.T)
            rayon = shapely.linestrings(np.stack([np.broadcast_to(v["p"], q.shape), v["p"] + d * (1 - .6 / D)[:, None]], 1))
            vu = np.setdiff1d(np.arange(len(q)), arbre.query(rayon, predicate="intersects")[0])
            if len(vu) < 4:
                continue
            a = np.degrees(np.unwrap(np.arctan2(*d[vu].T)))
            large, loin = np.ptp(a), np.median(D[vu])
            note = large - abs(loin - 28) * 1.2
            if 12 < large < 140 and note > best.get(i, (-99,))[0]:
                best[i] = note, v, (a.max() + a.min()) / 2, large, loin
    police, L = ImageFont.truetype("arial.ttf", 16), []
    for i, (_, v, a, large, loin) in sorted(best.items(), key=lambda k: geo[k[0]].centroid.x):
        site = np.degrees(np.arctan2(b.hauteur_toit[i] / 2 - OEIL, loin))
        im = redresser(v["fichier"], v["cap"], a, site, np.clip(large * 1.15, 50, 100))
        if np.asarray(im).mean() < 45:                       # tunnel
            continue
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 640, 20), fill="black")
        d.text((3, 1), f"{b.id_bati[i]} {str(b.nom[i])[:22]} E{geo[i].centroid.x - 225500:.0f} H{b.hauteur_toit[i]:.0f} {b.etages_deduits[i]} niv. {loin:.0f} m", fill="yellow", font=police)
        L.append(im)
    dossier = PRODUITS / "facades"
    dossier.mkdir(exist_ok=True)
    for k in range(0, len(L), 12):
        p = Image.new("RGB", (1920, 1600))
        for j, im in enumerate(L[k:k + 12]):
            p.paste(im, (j % 3 * 640, j // 3 * 400))
        p.save(dossier / f"planche_{k // 12}.jpg", quality=82)
    print(len(L), "immeubles", dossier)


if __name__ == "__main__":
    {"telecharger": telecharger, "planches": planches, "comparer": comparer}.get(sys.argv[-1], ecrire)()
