# ruff: noqa: E501 (a table, not code)
"""File names and metadata as they are found in real folders, with the right answer.

Each row: file name | metadata title | metadata authors (several with «;») | author | title | series | number
Books in the public domain or invented. A «~» before the metadata title marks a PDF or DOCX, whose metadata is less
reliable. An expected author of «-» means that nobody could tell: the program must not claim to know.
"""

CASES = """
# --- Author - Title
Jane Austen - Persuasion.epub|||Jane Austen|Persuasion||
Benito Pérez Galdós - Marianela.epub|||Benito Pérez Galdós|Marianela||
Emilia Pardo Bazán - Los pazos de Ulloa.pdf|||Emilia Pardo Bazán|Los pazos de Ulloa||
Marta Quiroga - La casa del faro.epub|||Marta Quiroga|La casa del faro||
Helen Bramwell - The Orchard Thief.mobi|||Helen Bramwell|The Orchard Thief||
Iago Souto - A néboa do norte.epub|||Iago Souto|A néboa do norte||
Émile Zola - Germinal.epub|||Émile Zola|Germinal||
Claire Dumont - Les jours de pluie.epub|||Claire Dumont|Les jours de pluie||
Leopoldo Alas Clarín - La Regenta.epub|||Leopoldo Alas Clarín|La Regenta||
R. J. Whitlock - Salt and Iron.epub|||R. J. Whitlock|Salt and Iron||
RJ Whitlock - Salt and Iron.epub|||R. J. Whitlock|Salt and Iron||
Rosalía de Castro - Follas novas.epub|||Rosalía de Castro|Follas novas||
Pedro Antonio de Alarcón - El sombrero de tres picos.epub|||Pedro Antonio de Alarcón|El sombrero de tres picos||
Lucía Ferreiro – El mapa de sal.epub|||Lucía Ferreiro|El mapa de sal||
Thomas Hardy — Tess of the d'Urbervilles.epub|||Thomas Hardy|Tess of the d'Urbervilles||
Anne Brontë - Agnes Grey.epub|||Anne Brontë|Agnes Grey||
# --- Title - Author
Persuasion - Jane Austen.epub|||Jane Austen|Persuasion||
La casa del faro - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||
The Orchard Thief - Helen Bramwell.pdf|||Helen Bramwell|The Orchard Thief||
Los años robados - Andrés Villalba.epub|||Andrés Villalba|Los años robados||
A néboa do norte - Iago Souto.epub|||Iago Souto|A néboa do norte||
Les jours de pluie - Claire Dumont.pdf|||Claire Dumont|Les jours de pluie||
Cañas y barro - Vicente Blasco Ibáñez.epub|||Vicente Blasco Ibáñez|Cañas y barro||
Middlemarch - George Eliot.epub|||George Eliot|Middlemarch||
Salt and Iron - R.J. Whitlock.epub|||R. J. Whitlock|Salt and Iron||
El jardín de las sombras - Laura Méndez Ortiz.epub|||Laura Méndez Ortiz|El jardín de las sombras||
The Time Machine by H. G. Wells.epub|||H. G. Wells|The Time Machine||
The Lost Harbour by Emily Carrow.epub|||Emily Carrow|The Lost Harbour||
Night Train to Lisbon Street by Peter Marsh.pdf|||Peter Marsh|Night Train to Lisbon Street||
Stand by Me - Thomas Reed.epub|||Thomas Reed|Stand by Me||
# --- Surname, Name
Austen, Jane - Emma.epub|||Jane Austen|Emma||
Pérez Galdós, Benito - Misericordia.epub|||Benito Pérez Galdós|Misericordia||
Quiroga, Marta - La casa del faro.epub|||Marta Quiroga|La casa del faro||
Whitlock, R. J. - Salt and Iron.epub|||R. J. Whitlock|Salt and Iron||
Dumont, Claire - Les jours de pluie.epub|||Claire Dumont|Les jours de pluie||
Emma - Austen, Jane.epub|||Jane Austen|Emma||
La casa del faro - Quiroga, Marta.epub|||Marta Quiroga|La casa del faro||
QUIROGA, MARTA - LA CASA DEL FARO.epub|||Marta Quiroga|La casa del faro||
Castro, Rosalía de - Cantares gallegos.epub|||Rosalía de Castro|Cantares gallegos||
Balzac, Honoré de - Le Père Goriot.epub|||Honoré de Balzac|Le Père Goriot||
Conan Doyle, Arthur - The Lost World.epub|||Arthur Conan Doyle|The Lost World||
Kowalczyk, Zbigniew - Winter Bridge.epub|||Zbigniew Kowalczyk|Winter Bridge||
# --- series in brackets or between dashes
Helen Bramwell - The Orchard Thief (Harrow Hill 2).epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Helen Bramwell - The Orchard Thief (Harrow Hill #2).epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Helen Bramwell - The Orchard Thief (Harrow Hill, Book 2).epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Helen Bramwell - [Harrow Hill 02] - The Orchard Thief.epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
[Harrow Hill 02] The Orchard Thief - Helen Bramwell.epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Helen Bramwell - Harrow Hill 02 - The Orchard Thief.epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Harrow Hill 02 - The Orchard Thief - Helen Bramwell.epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Marta Quiroga - Crónicas del Faro 03 - La marea negra.epub|||Marta Quiroga|La marea negra|Crónicas del Faro|3
La marea negra (Crónicas del Faro nº 3) - Marta Quiroga.epub|||Marta Quiroga|La marea negra|Crónicas del Faro|3
La marea negra (Crónicas del Faro 3) (Spanish Edition) - Marta Quiroga.mobi|||Marta Quiroga|La marea negra|Crónicas del Faro|3
Marta Quiroga - [Crónicas del Faro 1.5] - Interludio de invierno.epub|||Marta Quiroga|Interludio de invierno|Crónicas del Faro|1.5
Bramwell, Helen - Harrow Hill 03 - Ashes at Dawn.mobi|||Helen Bramwell|Ashes at Dawn|Harrow Hill|3
Claire Dumont - Les Gardiens du sel, tome 2 - La crique.epub|||Claire Dumont|La crique|Les Gardiens du sel|2
Claire Dumont - Les Gardiens du sel T02 - La crique.epub|||Claire Dumont|La crique|Les Gardiens du sel|2
Iago Souto - As illas perdidas 1 - O faro.epub|||Iago Souto|O faro|As illas perdidas|1
Andrés Villalba - Saga Los Navegantes 04 - Puerto Hondo.epub|||Andrés Villalba|Puerto Hondo|Los Navegantes|4
Andrés Villalba - Puerto Hondo (Los Navegantes IV).epub|||Andrés Villalba|Puerto Hondo|Los Navegantes|4
Andrés Villalba - Puerto Hondo (Trilogía Los Navegantes 3).epub|||Andrés Villalba|Puerto Hondo|Trilogía Los Navegantes|3
Thomas Reed - Northern Lights 1 - The Ice Road.epub|||Thomas Reed|The Ice Road|Northern Lights|1
Thomas Reed - The Ice Road (Northern Lights Book 1).epub|||Thomas Reed|The Ice Road|Northern Lights|1
Emily Carrow - Vol. 3 - The Long Tide.epub|||Emily Carrow|The Long Tide||3
01 - La casa del faro - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||1
01. La casa del faro - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||1
Marta Quiroga - 01 - La casa del faro.epub|||Marta Quiroga|La casa del faro||1
# --- noise from sites
The Orchard Thief (Helen Bramwell) (Z-Library).epub|||Helen Bramwell|The Orchard Thief||
La casa del faro (Marta Quiroga) (z-lib.org).epub|||Marta Quiroga|La casa del faro||
La casa del faro (Marta Quiroga) (Z-Library).pdf|~|admin|Marta Quiroga|La casa del faro||
The Orchard Thief (Harrow Hill 2) (Helen Bramwell) (Z-Library).epub|||Helen Bramwell|The Orchard Thief|Harrow Hill|2
Salt and Iron (R.J. Whitlock) (z-lib.org).epub|||R. J. Whitlock|Salt and Iron||
El mapa de sal (Lucía Ferreiro, Pablo Otero) (Z-Library).epub|||Lucía Ferreiro|El mapa de sal||
La sombra del roble (Nerea Zubiaurre) (Z-Library).epub|||Nerea Zubiaurre|La sombra del roble||
Winter Bridge (Zbigniew Kowalczyk) (Z-Library).pdf|||Zbigniew Kowalczyk|Winter Bridge||
Winter Bridge (Kowalczyk Zbigniew) (Z-Library).pdf|||Kowalczyk Zbigniew|Winter Bridge||
Emma -- Jane Austen -- Anna’s Archive.epub|||Jane Austen|Emma||
Winter Bridge -- Zbigniew Kowalczyk -- 2011 -- Harbour Press -- 9780306406157 -- 0cc175b9c0f1b6a831c399e269772661 -- Anna’s Archive.epub|||Zbigniew Kowalczyk|Winter Bridge||
Marta Quiroga - La casa del faro (epublibre).epub|||Marta Quiroga|La casa del faro||
Marta Quiroga - La casa del faro [12345] (r1.2).epub|||Marta Quiroga|La casa del faro||
La casa del faro - Marta Quiroga (1).epub|||Marta Quiroga|La casa del faro||
Copia de La casa del faro - Marta Quiroga.docx|||Marta Quiroga|La casa del faro||
_OceanofPDF.com_The_Orchard_Thief_-_Helen_Bramwell.epub|||Helen Bramwell|The Orchard Thief||
OceanofPDF.com The Orchard Thief - Helen Bramwell.pdf|||Helen Bramwell|The Orchard Thief||
La casa del faro - Marta Quiroga www.lectulandia.com.epub|||Marta Quiroga|La casa del faro||
# --- underscores, capitals, other marks
Marta_Quiroga_-_La_casa_del_faro.epub|||Marta Quiroga|La casa del faro||
Helen_Bramwell_-_The_Orchard_Thief.pdf|||Helen Bramwell|The Orchard Thief||
MARTA QUIROGA - LA CASA DEL FARO.pdf|||Marta Quiroga|La casa del faro||
LA CASA DEL FARO - MARTA QUIROGA.pdf|||Marta Quiroga|La casa del faro||
helen bramwell - the orchard thief.epub|||Helen Bramwell|The orchard thief||
la casa del faro - marta quiroga.epub|||Marta Quiroga|La casa del faro||
Helen.Bramwell.-.The.Orchard.Thief.epub|||Helen Bramwell|The Orchard Thief||
Marta Quiroga-La casa del faro.epub|||Marta Quiroga|La casa del faro||
Marta Quiroga. La casa del faro.epub|||Marta Quiroga|La casa del faro||
quiroga_marta-la_casa_del_faro.epub|||Marta Quiroga|La casa del faro||
Marta Quiroga - La casa del faro (2015).epub|||Marta Quiroga|La casa del faro||
Marta Quiroga (2015) - La casa del faro.epub|||Marta Quiroga|La casa del faro||
2015 - La casa del faro - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||
(2015) La casa del faro - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||
# --- numbers that belong to the title
1984 - George Orwell.epub|||George Orwell|1984||
George Orwell - 1984.epub|||George Orwell|1984||
1984.epub|1984|George Orwell|George Orwell|1984||
20.000 leguas de viaje submarino - Julio Verne.epub|||Julio Verne|20.000 leguas de viaje submarino||
Julio Verne - 20.000 leguas de viaje submarino.epub|||Julio Verne|20.000 leguas de viaje submarino||
20000 leguas de viaje submarino.epub|20.000 leguas de viaje submarino|Julio Verne|Julio Verne|20.000 leguas de viaje submarino||
20,000 Leagues Under the Sea - Jules Verne.epub|||Jules Verne|20,000 Leagues Under the Sea||
Catch-22 - Joseph Heller.epub|||Joseph Heller|Catch-22||
Joseph Heller - Catch-22.epub|||Joseph Heller|Catch-22||
Catch-22.epub|Catch-22|Joseph Heller|Joseph Heller|Catch-22||
2001 - Arthur C. Clarke.epub|||Arthur C. Clarke|2001||
2001. Una odisea espacial - Arthur C. Clarke.epub|||Arthur C. Clarke|2001. Una odisea espacial||
2001 A Space Odyssey - Arthur C. Clarke.epub|||Arthur C. Clarke|2001 A Space Odyssey||
Ray Bradbury - Fahrenheit 451.epub|||Ray Bradbury|Fahrenheit 451||
Fahrenheit 451 - Ray Bradbury.epub|||Ray Bradbury|Fahrenheit 451||
Fahrenheit 451.epub|Fahrenheit 451|Ray Bradbury|Ray Bradbury|Fahrenheit 451||
Julio Verne - La vuelta al mundo en 80 días.epub|||Julio Verne|La vuelta al mundo en 80 días||
Around the World in 80 Days - Jules Verne.epub|||Jules Verne|Around the World in 80 Days||
La vuelta al mundo en 80 días.epub|La vuelta al mundo en 80 días|Julio Verne|Julio Verne|La vuelta al mundo en 80 días||
El 93 - Victor Hugo.epub|||Victor Hugo|El 93||
The 39 Steps - John Buchan.epub|||John Buchan|The 39 Steps||
39 Steps - John Buchan.epub|||John Buchan|39 Steps||
100 poemas - Lucía Ferreiro.epub|||Lucía Ferreiro|100 poemas||
12 Hours to Midnight - Thomas Reed.epub|||Thomas Reed|12 Hours to Midnight||
365 días - Laura Méndez Ortiz.epub|||Laura Méndez Ortiz|365 días||
Laura Méndez Ortiz - 13 razones para volver.epub|||Laura Méndez Ortiz|13 razones para volver||
Room 13 - Emily Carrow.epub|||Emily Carrow|Room 13||
Emily Carrow - Room 13.epub|Room 13|Emily Carrow|Emily Carrow|Room 13||
Apollo 13.epub|Apollo 13|Thomas Reed|Thomas Reed|Apollo 13||
Thomas Reed - Station Eleven Forty.epub|||Thomas Reed|Station Eleven Forty||
Henry V - William Shakespeare.epub|||William Shakespeare|Henry V||
William Shakespeare - Henry IV.epub|Henry IV|William Shakespeare|William Shakespeare|Henry IV||
Episodios de 1808 - Andrés Villalba.epub|||Andrés Villalba|Episodios de 1808||
# --- articles after a comma
Orchard Thief, The - Helen Bramwell.epub|||Helen Bramwell|The Orchard Thief||
casa del faro, La - Marta Quiroga.epub|||Marta Quiroga|La casa del faro||
Marta Quiroga - Casa del faro, La.epub|||Marta Quiroga|La casa del faro||
Helen Bramwell - Orchard Thief, The.epub|Orchard Thief, The|Bramwell, Helen|Helen Bramwell|The Orchard Thief||
Jours de pluie, Les - Claire Dumont.epub|||Claire Dumont|Les jours de pluie||
# --- titles with names, places or pairs that look like people
Anna Karenina - León Tolstói.epub|||León Tolstói|Anna Karenina||
Anna Karénina - Leo Tolstoy.epub|||Leo Tolstoy|Anna Karénina||
David Copperfield - Charles Dickens.epub|||Charles Dickens|David Copperfield||
Charles Dickens - Oliver Twist.epub|||Charles Dickens|Oliver Twist||
Jane Eyre - Charlotte Brontë.epub|||Charlotte Brontë|Jane Eyre||
Doña Perfecta - Benito Pérez Galdós.epub|||Benito Pérez Galdós|Doña Perfecta||
Daisy Miller - Henry James.epub|||-|||
Romeo y Julieta - William Shakespeare.epub|||William Shakespeare|Romeo y Julieta||
Helen Bramwell - Black River.epub|||Helen Bramwell|Black River||
Black River - Helen Bramwell.epub|||Helen Bramwell|Black River||
Silent Water - Zbigniew Kowalczyk.epub|||-|||
Madame Bovary - Gustave Flaubert.epub|||Gustave Flaubert|Madame Bovary||
Don Quijote de la Mancha - Miguel de Cervantes.epub|||Miguel de Cervantes|Don Quijote de la Mancha||
Tristana.epub|Tristana|Benito Pérez Galdós|Benito Pérez Galdós|Tristana||
Peter Pan.epub|Peter Pan|J. M. Barrie|J. M. Barrie|Peter Pan||
Peter Pan - J.M. Barrie.epub|||J. M. Barrie|Peter Pan||
# --- good metadata
x1.epub|Persuasion|Jane Austen|Jane Austen|Persuasion||
book.mobi|The Orchard Thief|Bramwell, Helen|Helen Bramwell|The Orchard Thief||
faro.epub|La casa del faro (Crónicas del Faro nº 1)|Marta Quiroga|Marta Quiroga|La casa del faro|Crónicas del Faro|1
faro2.epub|La marea negra: Crónicas del Faro, Libro 2|Marta Quiroga|Marta Quiroga|La marea negra: Crónicas del Faro||2
ot.azw3|The Orchard Thief (Harrow Hill Book 2)|Helen Bramwell|Helen Bramwell|The Orchard Thief|Harrow Hill|2
ot.azw3|The Orchard Thief: Book 2 of the Harrow Hill Series|Helen Bramwell|Helen Bramwell|The Orchard Thief|Harrow Hill|2
sal.epub|LA CASA DEL FARO|QUIROGA, MARTA|Marta Quiroga|La casa del faro||
mv.epub|MaldiciÃ³n eterna|MartÃ­n Quiroga|Martín Quiroga|Maldición eterna||
crique.epub|La crique (Les Gardiens du sel, #2)|Claire Dumont|Claire Dumont|La crique|Les Gardiens du sel|2
norte.epub|A néboa do norte|Souto, Iago|Iago Souto|A néboa do norte||
La casa del faro.epub|La casa del faro|Marta Quiroga;Joan Vidal|Marta Quiroga|La casa del faro||
El mapa de sal.epub|El mapa de sal|Lucía Ferreiro & Pablo Otero|Lucía Ferreiro|El mapa de sal||
El mapa de sal.epub|El mapa de sal|Lucía Ferreiro y Pablo Otero|Lucía Ferreiro|El mapa de sal||
El mapa de sal.epub|El mapa de sal|Ferreiro, Lucía; Otero, Pablo|Lucía Ferreiro|El mapa de sal||
El mapa de sal.epub|El mapa de sal|Lucía Ferreiro, Pablo Otero|Lucía Ferreiro|El mapa de sal||
Bridge.epub|Winter Bridge|Zbigniew Kowalczyk and Helen Bramwell|Zbigniew Kowalczyk|Winter Bridge||
Letters.epub|Letters|Martin Luther King, Jr.|Martin Luther King, Jr.|Letters||
Poemas.epub|Poemas|Safo|Safo|Poemas||
Voltaire - Candide.epub|Candide|Voltaire|Voltaire|Candide||
Voltaire - Candide.epub|||Voltaire|Candide||
# --- missing or junk metadata
Marta Quiroga - La casa del faro.epub|Unknown|Unknown|Marta Quiroga|La casa del faro||
Marta Quiroga - La casa del faro.pdf|~Microsoft Word - faro_final.doc|Usuario|Marta Quiroga|La casa del faro||
Helen Bramwell - The Orchard Thief.pdf|~untitled|Administrator|Helen Bramwell|The Orchard Thief||
La casa del faro - Marta Quiroga.epub|La casa del faro - Marta Quiroga|Desconocido|Marta Quiroga|La casa del faro||
La casa del faro.epub|Marta Quiroga - La casa del faro|Unknown|Marta Quiroga|La casa del faro||
La casa del faro.epub|La casa del faro|La casa del faro|-|La casa del faro||
Marta Quiroga - La casa del faro.epub|La casa del faro|calibre|Marta Quiroga|La casa del faro||
Marta Quiroga - La casa del faro.pdf|~|pepe83|Marta Quiroga|La casa del faro||
La casa del faro.pdf|~La casa del faro|Curro|-|La casa del faro||
Apuntes de química.pdf|~Apuntes de química|HP|-|Apuntes de química||
documento1.docx|~|Usuario de Windows|-|||
Manual de instalación.pdf|~|Adobe InDesign|-|Manual de instalación||
Harrow Hill 02 - The Orchard Thief.epub|||-|The Orchard Thief|Harrow Hill|2
La casa del faro.epub|||-|La casa del faro||
Winter Bridge.epub|||-|Winter Bridge||
Guía de Lisboa - Edición 2019.pdf|||-|||
Matemáticas 2 - Ejercicios resueltos.pdf|||-|||
Física - Tema 3.pdf|||-|||
Real Madrid - Historia de un club.pdf|||-|||
New York - Travel Guide.pdf|||-|||
Buenos Aires - Mapa.pdf|||-|||
# --- the metadata names the translator, the publisher or the shelf
Jane Austen - Emma.epub|Emma|Jane Austen;Marta Quiroga|Jane Austen|Emma||
Jane Austen - Emma.epub|Emma|Marta Quiroga (Translator);Jane Austen|Jane Austen|Emma||
Jane Austen - Emma.epub|Emma|Marta Quiroga (traductora);Jane Austen|Jane Austen|Emma||
Emma.epub|Emma|Jane Austen (Author)|Jane Austen|Emma||
Emma.epub|Emma|Jane Austen [Austen, Jane]|Jane Austen|Emma||
Emma.epub|Emma|Austen, Jane, 1775-1817|Jane Austen|Emma||
Jane Austen - Emma.pdf|~Emma|Ediciones del Faro|Jane Austen|Emma||
Jane Austen - Emma.pdf|~Emma|Marta Quiroga|Jane Austen|Emma||
# --- several authors in the name
Lucía Ferreiro, Pablo Otero - El mapa de sal.epub|||Lucía Ferreiro|El mapa de sal||
Lucía Ferreiro y Pablo Otero - El mapa de sal.epub|||Lucía Ferreiro|El mapa de sal||
Lucía Ferreiro & Pablo Otero - El mapa de sal.epub|||Lucía Ferreiro|El mapa de sal||
El mapa de sal - Lucía Ferreiro y Pablo Otero.epub|||Lucía Ferreiro|El mapa de sal||
El mapa de sal - Lucía Ferreiro, Pablo Otero.epub|||Lucía Ferreiro|El mapa de sal||
Thomas Reed and Emily Carrow - The Ice Road.epub|||Thomas Reed|The Ice Road||
Ferreiro, Lucía & Otero, Pablo - El mapa de sal.epub|||Lucía Ferreiro|El mapa de sal||
# --- folders
Marta Quiroga/La casa del faro.epub|||Marta Quiroga|La casa del faro||
Quiroga, Marta/La casa del faro.epub|||Marta Quiroga|La casa del faro||
Marta Quiroga/Crónicas del Faro/02 - La marea negra.epub|||Marta Quiroga|La marea negra||2
Jane Austen/Emma/Emma.epub|||Jane Austen|Emma||
Libros/Novela negra/Winter Bridge.epub|||-|Winter Bridge||
# --- a second lot, written after the rules
Pardo Bazán - Insolación.epub|||Emilia Pardo Bazán|Insolación||
Dickens - Hard Times.epub|||Charles Dickens|Hard Times||
Hard Times - Dickens.epub|||Charles Dickens|Hard Times||
hard-times-dickens.epub|Hard Times|Charles Dickens|Charles Dickens|Hard Times||
hard-times-dickens.pdf|~|Charles Dickens|Charles Dickens|Hard times||
Ortega y Gasset, José - La rebelión de las masas.epub|||José Ortega y Gasset|La rebelión de las masas||
José Ortega y Gasset - La rebelión de las masas.epub|||José Ortega y Gasset|La rebelión de las masas||
Santiago Ramón y Cajal - Charlas de café.epub|||Santiago Ramón y Cajal|Charlas de café||
Jean-Paul Mercier - Le port.epub|||Jean-Paul Mercier|Le port||
Le port - Jean-Paul Mercier.epub|||Jean-Paul Mercier|Le port||
Ingeborg Van der Meer - De brug.epub|||Ingeborg Van der Meer|De brug||
Xoán Carballeira - O muíño vello.epub|||Xoán Carballeira|O muíño vello||
O muíño vello - Xoán Carballeira.pdf|~O muíño vello|Xerox|Xoán Carballeira|O muíño vello||
O muíño vello (Xoán Carballeira) (z-lib.org).epub|||Xoán Carballeira|O muíño vello||
Fahrid Benslimane - The Salt Road.epub|||Fahrid Benslimane|The Salt Road||
The Salt Road (Fahrid Benslimane).epub|||Fahrid Benslimane|The Salt Road||
Martínez Ruiz, José Luis - Tierra seca.epub|||José Luis Martínez Ruiz|Tierra seca||
tierra.epub|Tierra seca|Martínez Ruiz, José Luis|José Luis Martínez Ruiz|Tierra seca||
tierra.epub|Tierra seca|José Luis Martínez Ruiz, Ana Belén Soto|José Luis Martínez Ruiz|Tierra seca||
Tierra seca - José Luis Martínez Ruiz [Trilogía del Sur 1].epub|||José Luis Martínez Ruiz|Tierra seca|Trilogía del Sur|1
Trilogía del Sur I - Tierra seca - José Luis Martínez Ruiz.epub|||José Luis Martínez Ruiz|Tierra seca|Trilogía del Sur|1
José Luis Martínez Ruiz - Trilogía del Sur II - Agua mansa.epub|||José Luis Martínez Ruiz|Agua mansa|Trilogía del Sur|2
Agua mansa (Trilogía del Sur, Libro 2) - José Luis Martínez Ruiz.epub|||José Luis Martínez Ruiz|Agua mansa|Trilogía del Sur|2
The Glass Tower (The Watchers Book 3) - Nadia Holt.epub|||Nadia Holt|The Glass Tower|The Watchers|3
Nadia Holt - The Watchers #3 - The Glass Tower.epub|||Nadia Holt|The Glass Tower|The Watchers|3
The Glass Tower_ The Watchers, Book 3 - Nadia Holt.epub|||Nadia Holt|The Glass Tower: The Watchers||3
gt.epub|The Glass Tower: A Novel (The Watchers)|Nadia Holt|Nadia Holt|The Glass Tower: A Novel (The Watchers)||
Nadia Holt - The Watchers 01-03 - Omnibus.epub|||Nadia Holt|||
NADIA HOLT - THE GLASS TOWER (THE WATCHERS 3).epub|||Nadia Holt|The Glass Tower|The Watchers|3
Holt, Nadia - The Glass Tower (2009).pdf|~The Glass Tower|nholt|Nadia Holt|The Glass Tower||
The Glass Tower - Nadia Holt (retail).epub|||Nadia Holt|The Glass Tower||
The Glass Tower - Nadia Holt - Copy.epub|||Nadia Holt|The Glass Tower||
The Glass Tower by Nadia Holt (z-lib.org).epub|||Nadia Holt|The Glass Tower||
The Glass Tower by Nadia Holt [Holt, Nadia] (z-lib.org).epub|||Nadia Holt|The Glass Tower||
451 grados - Nadia Holt.epub|||Nadia Holt|451 grados||
7 días en Lugo - Xoán Carballeira.epub|||Xoán Carballeira|7 días en Lugo||
2666 noches - Nadia Holt.epub|||Nadia Holt|2666 noches||
2084 - Nadia Holt.epub|||Nadia Holt|2084||
Nadia Holt - 2084.epub|||Nadia Holt|2084||
Nadia Holt - 2084 (2019).epub|||Nadia Holt|2084||
Ana Ruiz - Libro 1.txt|||Ana Ruiz|||
Nadia Holt - 300.epub|||Nadia Holt|300||
Area 51 - Nadia Holt.epub|||Nadia Holt|Area 51||
B-17 - Nadia Holt.epub|||Nadia Holt|B-17||
Hansel y Gretel - Hermanos Grimm.epub|||Hermanos Grimm|Hansel y Gretel||
Sherlock Holmes - Estudio en escarlata - Arthur Conan Doyle.epub|||Arthur Conan Doyle|Sherlock Holmes - Estudio en escarlata||
Stephen Hawking - Una biografía - Nadia Holt.epub||Nadia Holt|Nadia Holt|Stephen Hawking - Una biografía||
Vida de Cervantes.epub|Vida de Cervantes||-|Vida de Cervantes||
Cervantes - Biografía.pdf|||-|||
San Sebastián - Guía de la ciudad.pdf|||-|||
Python - Curso práctico.pdf|~Curso|Nadia Holt|Nadia Holt|||
Santiago de Compostela - Historia y arte.pdf|||-|||
Isabel la Católica - Biografía.pdf|||-|||
Segunda Guerra Mundial - Resumen.pdf|||-|||
Derecho Civil - Apuntes.pdf|||-|||
Harry Potter - Unofficial Cookbook.pdf|||-|||
Marketing Digital - Guía completa.pdf|||-|||
VV.AA. - Cuentos de invierno.epub|||-|Cuentos de invierno||
AA. VV. - Cuentos de invierno.epub|Cuentos de invierno|AA. VV.|-|Cuentos de invierno||
Anónimo - Lazarillo de Tormes.epub|||Anónimo|Lazarillo de Tormes||
"""


def rows():
    """(file name, data, author, title, series, number); author «-» when it cannot be known."""
    for line in CASES.strip().splitlines():
        if line.startswith("#"):
            continue
        parts = line.split("|")
        name, title, authors, author, expected, series, number = parts
        data = {"title": title.lstrip("~"), "authors": [a.strip() for a in authors.split(";") if a.strip()]}
        if title.startswith("~"):
            data["loose"] = True
        yield name, data, author, expected, series, number
