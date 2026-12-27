"""The zones of the world the posters of the national teams are divided into."""

OTHERS = "Other national teams"
ZONES = {  # the teams' names in the game
    "Northern Europe": "Denmark, England, Estonia, Faroe Islands, Finland, Iceland, Ireland, Latvia, Lithuania, "
    "Northern Ireland, Norway, Scotland, Sweden, Wales",
    "Western and Central Europe": "Austria, Belgium, Czech Republic, France, Germany, Hungary, Liechtenstein, "
    "Luxembourg, Netherlands, Poland, Slovakia, Switzerland",
    "Southern Europe and Mediterranean": "Andorra, Cyprus, Gibraltar, Greece, Israel, Italy, Malta, Portugal, San "
    "Marino, Spain, Turkey",
    "Balkans": "Albania, Bosnia and Herzegovina, Bulgaria, Croatia, Kosovo, Montenegro, North Macedonia, Romania, "
    "Serbia, Slovenia",
    "Eastern Europe and Caucasus": "Armenia, Azerbaijan, Belarus, Georgia, Kazakhstan, Moldova, Russia, Ukraine",
    "North and West Africa": "Algeria, Benin, Burkina Faso, Cabo Verde, Côte D'Ivoire, Egypt, Ghana, Guinea, Mali, "
    "Morocco, Nigeria, Senegal, Togo, Tunisia",
    "Central, East and Southern Africa": "Angola, Botswana, Cameroon, Congo, Congo DR, Gabon, Kenya, Madagascar, "
    "Somalia, South Africa, Tanzania, Uganda, Zambia, Zimbabwe",
    "North and Central America, Caribbean": "Canada, Costa Rica, Curacao, El Salvador, Guatemala, Haiti, Honduras, "
    "Jamaica, Mexico, Panama, Trinidad and Tobago, United States",
    "South America": "Argentina, Bolivia, Brazil, Chile, Colombia, Ecuador, Paraguay, Peru, Uruguay, Venezuela",
    "Western Asia": "Bahrain, Iran, Iraq, Jordan, Kuwait, Lebanon, Oman, Palestine, Qatar, Saudi Arabia, Syria, "
    "United Arab Emirates, Yemen",
    "Central and South Asia": "Afghanistan, Bangladesh, India, Kyrgyzstan, Nepal, Pakistan, Tajikistan, Uzbekistan",
    "Southeast Asia": "Brunei Darussalam, Cambodia, Indonesia, Laos, Malaysia, Myanmar, Philippines, Singapore, "
    "Thailand, Vietnam",
    "East Asia and Oceania": "Australia, China, Hong Kong, Japan, New Zealand, North Korea, South Korea",
}


def by_zone(teams) -> dict[str, list]:
    """zone -> its teams, in the order of ZONES; the ones in no zone are in OTHERS"""
    left = {t.name: t for t in teams}
    out = {z: [left.pop(n) for n in names.split(", ") if n in left] for z, names in ZONES.items()}
    out[OTHERS] = list(left.values())
    return {z: ts for z, ts in out.items() if ts}
