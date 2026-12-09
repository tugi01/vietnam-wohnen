/* Vietnam Wohnen: vietnamesische Inseratstitel ins Deutsche, direkt im Browser, ohne Dienst und ohne Kosten.
   Getestete Übersetzungsmodelle (OPUS-MT, NLLB, M2M100) haben bei diesen Titeln Dinge erfunden: Ortsnamen wurden zu
   Wörtern („Bình Thạnh“ zu „Frieden“, „Cầu Giấy“ zu „Papierbrücke“), aus Preisen wurden Dollar, aus Kellern Tunnel.
   Mietinserate sind aber formelhaft. Deshalb übersetzt hier ein Fachwörterbuch nur die Begriffe, die es sicher kennt
   (längster Treffer zuerst), und lässt alles andere stehen. Namen von Straßen, Bezirken und Anlagen bleiben so richtig.
   Prüfung: tests/vi-check.mjs (Abdeckung über alle Titel, Stichproben). */
'use strict';
const VI_RX = /[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]/i;
// Wörterbuch: vietnamesisch (klein, mit Zeichen) -> deutsch. Ein leerer Eintrag lässt das Wort weg.
const VI_DICT = Object.entries({
  // Angebot
  'cho thuê':'zu vermieten', 'cần cho thuê':'zu vermieten', 'cho thuê gấp':'dringend zu vermieten', 'cho thuê nhanh':'schnell zu vermieten',
  'cần cho thuê gấp':'dringend zu vermieten', 'cần cho thuê nhanh':'schnell zu vermieten', 'thuê':'Miete', 'cần thuê':'gesucht',
  'chính chủ':'vom Eigentümer', 'chủ nhà':'Eigentümer', 'không qua môi giới':'ohne Makler', 'miễn phí môi giới':'ohne Maklergebühr',
  'khai trương':'neu eröffnet', 'siêu phẩm':'Spitzenangebot', 'hot':'gefragt', 'giảm giá':'reduziert', 'ưu đãi':'Angebot',
  'trống sẵn':'sofort frei', 'sẵn':'frei', 'dọn vào ở ngay':'sofort beziehbar', 'vào ở ngay':'sofort beziehbar', 'ở ngay':'sofort beziehbar',
  'cho thuê dài hạn':'langfristig zu vermieten', 'dài hạn':'langfristig', 'ngắn hạn':'kurzfristig', 'theo ngày':'tageweise', 'theo tháng':'monatsweise',
  // Wohnform
  'căn hộ':'Wohnung', 'căn':'Wohnung', 'căn hộ chung cư':'Wohnung', 'chung cư':'Wohnanlage', 'chung cư mini':'kleine Wohnanlage',
  'căn hộ cao cấp':'gehobene Wohnung', 'căn hộ mini':'Miniwohnung', 'căn hộ dịch vụ':'Serviced Apartment', 'chdv':'Serviced Apartment',
  'căn hộ studio':'Studio', 'studio':'Studio', 'căn góc':'Eckwohnung', 'căn hộ góc':'Eckwohnung', 'duplex':'Maisonette', 'penthouse':'Penthouse',
  'officetel':'Officetel', 'shophouse':'Shophouse', 'apartment':'Apartment', 'condotel':'Condotel',
  'nhà':'Haus', 'nhà nguyên căn':'ganzes Haus', 'nguyên căn':'ganzes Haus', 'nhà riêng':'Einfamilienhaus', 
  'nhà phố':'Stadthaus', 'nhà mặt tiền':'Haus an der Straße', 'nhà mặt phố':'Haus an der Straße', 'mặt tiền':'an der Straße', 'mặt tiền đường':'an der Straße',
  'mặt phố':'an der Straße', 'nhà hẻm':'Haus in der Gasse', 'nhà trong hẻm':'Haus in der Gasse', 'hẻm':'Gasse', 'hẻm xe hơi':'Gasse für Autos', 'ngõ':'Gasse', 'kiệt':'Gasse',
  'biệt thự':'Villa', 'biệt thự sân vườn':'Villa mit Garten', 'villa':'Villa', 'nhà vườn':'Gartenhaus', 'homestay':'Homestay',
  'phòng trọ':'Zimmer', 'nhà trọ':'Zimmer', 'phòng':'Zimmer', 'phòng trọ giá rẻ':'günstiges Zimmer', 'ký túc xá':'Wohnheim', 'ktx':'Wohnheim', 'sleepbox':'Schlafkabine',
  'ở ghép':'WG', 'tìm người ở ghép':'Mitbewohner gesucht', 'cửa hàng':'Laden', 'văn phòng':'Büro', 'mặt bằng':'Gewerbefläche', 'kinh doanh':'Gewerbe', 'kd':'Gewerbe',
  'mọi mô hình':'jede Nutzung', 'kinh doanh mọi mô hình':'für jede Nutzung',
  // Räume
  'phòng ngủ':'Schlafzimmer', 'p ngủ':'Schlafzimmer', 'pn':'Schlafzimmer', 'phòng tắm':'Bad', 'wc':'Bad', 'vệ sinh':'Bad', 'toilet':'Bad',
  'phòng khách':'Wohnzimmer', 'bếp':'Küche', 'tách bếp':'separate Küche', 'bếp riêng':'eigene Küche', 'phòng bếp':'Küche',
  'ban công':'Balkon', 'bancol':'Balkon', 'bancon':'Balkon', 'bacol':'Balkon', 'cửa sổ':'Fenster', 'cửa sổ lớn':'großes Fenster', 'cửa sổ trời':'Dachfenster',
  'gác':'Zwischengeschoss', 'gác lửng':'Zwischengeschoss', 'có gác':'mit Zwischengeschoss', 'gác cao':'hohes Zwischengeschoss', 'không gác':'ohne Zwischengeschoss',
  'tầng':'Etage', 'lầu':'Etage', 'trệt':'Erdgeschoss', 'tầng trệt':'Erdgeschoss', 'sân thượng':'Dachterrasse', 'sân':'Hof', 'sân vườn':'Garten', 'vườn':'Garten',
  'hầm':'Tiefgarage', 'chỗ để xe':'Stellplatz', 'để xe':'Stellplatz', 'gara':'Garage', 'garage':'Garage',
  // Ausstattung
  'nội thất':'Möbel', 'full nội thất':'voll möbliert', 'đầy đủ nội thất':'voll möbliert', 'nội thất đầy đủ':'voll möbliert', 'full nt':'voll möbliert', 'nt':'Möbel',
  'full đồ':'voll möbliert', 'full':'voll', 'có nội thất':'möbliert', 'nội thất cơ bản':'teilmöbliert', 'cơ bản':'einfach', 'nội thất cao cấp':'hochwertig möbliert',
  'nội thất mới':'neue Möbel', 'nội thất đẹp':'schöne Möbel', 'không nội thất':'unmöbliert', 'nhà trống':'unmöbliert', 'trống':'frei',
  'đầy đủ tiện nghi':'voll ausgestattet', 'tiện nghi':'Ausstattung', 'tiện ích':'Ausstattung', 'đầy đủ':'komplett',
  'máy lạnh':'Klimaanlage', 'điều hòa':'Klimaanlage', 'điều hoà':'Klimaanlage', 'máy giặt':'Waschmaschine', 'máy giặt riêng':'eigene Waschmaschine',
  'tủ lạnh':'Kühlschrank', 'máy nước nóng':'Warmwasserbereiter', 'nóng lạnh':'Warmwasser', 'bình nóng lạnh':'Warmwasserbereiter', 'giường':'Bett', 'tủ':'Schrank',
  'rèm':'Vorhänge', 'thang máy':'Aufzug', 'hồ bơi':'Pool', 'bể bơi':'Pool', 'gym':'Fitnessraum', 'bảo vệ':'Wachdienst', 'an ninh':'sicher', 'camera':'Kamera',
  'giờ giấc tự do':'freie Zeiten', 'tự do':'frei', 'không chung chủ':'ohne Vermieter im Haus', 'thú cưng':'Haustiere', 'nuôi thú cưng':'Haustiere erlaubt',
  'view':'Blick', 'view sông':'Flussblick', 'view biển':'Meerblick', 'view hồ':'Seeblick', 'view thành phố':'Stadtblick', 'view đẹp':'schöner Blick',
  // Eigenschaften
  'mới':'neu', 'mới xây':'Neubau', 'xây mới':'Neubau', 'mới tinh':'brandneu', 'đẹp':'schön', 'siêu đẹp':'sehr schön', 'xinh':'hübsch',
  'cao cấp':'gehoben', 'sang trọng':'luxuriös', 'hiện đại':'modern', 'rộng':'geräumig', 'rộng rãi':'geräumig', 'lớn':'groß', 'nhỏ':'klein', 'mini':'Mini',
  'thoáng':'luftig', 'thoáng mát':'luftig', 'mát':'kühl', 'sáng':'hell', 'yên tĩnh':'ruhig', 'sạch sẽ':'sauber', 'sạch':'sauber', 'xịn':'edel', 'siêu xịn':'sehr edel',
  'giá rẻ':'günstig', 'rẻ':'günstig', 'giá tốt':'guter Preis', 'giá hợp lý':'fairer Preis', 'tốt':'gut', 'giá':'Preis', 'giá chỉ':'nur', 'chỉ':'nur', 'chỉ từ':'ab', 'từ':'ab',
  'tháng':'Monat', 'năm':'Jahr', 'ngày':'Tag', 'triệu':'Mio ₫', 'tỷ':'Mrd ₫', 'triệu tháng':'Mio ₫ im Monat', 'diện tích':'Fläche', 'dt':'Fläche', 'dtsd':'Nutzfläche',
  'mt':'Front', 'ngang':'Breite', 'dài':'Länge', 'hướng':'Ausrichtung', 'sổ hồng':'mit Grundbuch', 'người':'Personen',
  // Lage
  'gần':'nahe', 'ngay':'direkt bei', 'ngay trung tâm':'direkt im Zentrum', 'trung tâm':'Zentrum', 'tại':'in', 'ở':'in', 'khu':'Gebiet', 'khu vực':'Gegend',
  'khu dân cư':'Wohngebiet', 'kdc':'Wohngebiet', 'quận':'Bezirk', 'huyện':'Kreis', 'phường':'Ortsteil', 'thành phố':'Stadt', 'tp':'Stadt', 'tphcm':'HCMC',
  'tp hcm':'HCMC', 'hcm':'HCMC', 'sài gòn':'Saigon', 'đường':'Straße', 'mặt đường':'an der Straße', 'phố':'Straße', 'sông':'Fluss', 'biển':'Meer',
  'gần biển':'nahe am Meer', 'hồ chí minh':'Ho-Chi-Minh-Stadt', 'tp hồ chí minh':'Ho-Chi-Minh-Stadt', 'thành phố hồ chí minh':'Ho-Chi-Minh-Stadt', 'chợ lớn':'Chợ Lớn', 'chợ':'Markt', 'siêu thị':'Supermarkt', 'trường học':'Schule', 'đại học':'Uni', 'đh':'Uni', 'bệnh viện':'Krankenhaus',
  'công viên':'Park', 'sân bay':'Flughafen', 'ngã tư':'Kreuzung', 'bến xe':'Busbahnhof', 'trung tâm thương mại':'Einkaufszentrum', 'xe hơi':'Auto', 'ô tô':'Auto',
  'oto':'Auto', 'xe tải':'LKW', 'xe máy':'Motorrad', 'đi bộ':'zu Fuß', 'phút':'Minuten', 'thuận tiện':'gut erreichbar', 'di chuyển':'Anbindung',
  'gần đủ nội thất':'fast voll möbliert', 'đủ nội thất':'voll möbliert', 'ntcb':'teilmöbliert', 'ntđđ':'voll möbliert', 'view hồ bơi':'Blick auf den Pool',
  'ngủ':'Schlafzimmer', 'riêng':'eigene', 'nhiều':'mehrere', 'còn':'noch', 'miễn phí':'kostenlos', 'free':'kostenlos', 'quản lý':'Verwaltung', 'phí quản lý':'Verwaltungsgebühr',
  'pql':'Verwaltungsgebühr', 'phí dịch vụ':'Servicegebühr', 'bao':'inklusive', 'bao phí':'inklusive Gebühren', 'điện nước':'Strom und Wasser', 'giá nhà nước':'staatlicher Tarif',
  'cc':'Wohnanlage', 'ch':'Wohnung', 'mtkd':'Straßenfront für Gewerbe', 'cổng':'Tor', 'cty':'Firma', 'công ty':'Firma', 'tin thật':'echtes Angebot', 'sắn':'frei',
  'suốt':'durchgehend', 'lửng':'Zwischengeschoss', 'trêt':'Erdgeschoss', 'dh':'Uni', 'sinh viên':'Studenten', 'học sinh':'Schüler', 'liền kề':'Reihenhaus',
  'thiết kế':'Design', 'số':'Nr', 'cạnh':'neben', 'bên cạnh':'neben', 'nằm':'liegt', 'nhận nhà':'Übergabe', 'mạng':'Internet', 'wifi':'WLAN', 'internet':'Internet',
  'đồ đạc':'Möbel', 'cửa chính':'Haupteingang', 'sau':'hinter', 'trước':'vor', 'kế bên':'neben', 'đối diện':'gegenüber', 'trung tâm thành phố':'Stadtzentrum',
  'đủ tiện nghi':'voll ausgestattet', 'nội thất đủ':'voll möbliert', 'đủ':'komplett', 'nôi thất':'Möbel', 'full nôi thất':'voll möbliert', 'liền':'sofort', 'ở liền':'sofort beziehbar',
  'vào ở liền':'sofort beziehbar', 'được':'', 'đi chung':'gemeinsam genutzt', 'lối đi':'Zugang', 'lối đi riêng':'eigener Eingang', 'đỗ cửa':'Parken vor der Tür', 'cửa':'Tür',
  'tiện đi':'gut erreichbar', 'tiện qua':'gut erreichbar', 'hình thật':'echte Fotos', 'ảnh thật':'echte Fotos', 'giá thật':'echter Preis', 'thật':'echt', 'chủ gửi':'Eigentümer bietet',
  'cả':'ganz', 'nhân viên':'Angestellte', 'phù hợp':'geeignet', 'dự án':'Projekt', 'cam kết':'garantiert', 'mỗi':'jeden', 'hđ':'Vertrag', 'hợp đồng':'Vertrag',
  'tính thêm':'zuzüglich', 'sát':'direkt an', 'kđt':'Stadtviertel', 'khu đô thị':'Stadtviertel', 'mét':'m', 'nước':'Wasser', 'gia đình':'Familie', 'cặp đôi':'Paar',
  'lầu cao':'hohe Etage', 'tầng cao':'hohe Etage', 'cao':'hoch', 'tòa':'Gebäude', 'toà':'Gebäude', 'đủ đồ':'voll möbliert', 'giá hấp dẫn':'attraktiver Preis',
  'hấp dẫn':'attraktiv', 'fullnt':'voll möbliert', 'ntcc':'hochwertig möbliert', 'kcn':'Industriegebiet', 'khu công nghiệp':'Industriegebiet', 'cv':'Park', 'tp hcm':'HCMC',
  'gỗ':'Holz', 'nội thất gỗ':'Holzmöbel', 'full nội thất gỗ':'voll möbliert mit Holzmöbeln', 'bồn tắm':'Badewanne', 'vòi sen':'Dusche', 'cầu thang':'Treppe',
  // Füllwörter
  'có':'mit', 'và':'und', 'cho':'für', 'của':'von', 'với':'mit', 'không':'ohne', 'các':'', 'những':'', 'rất':'sehr', 'cực':'sehr', 'siêu':'super', 'nhất':'am besten',
  'cần':'', 'gấp':'dringend', 'nhanh':'schnell', 'liên hệ':'Kontakt', 'lh':'Kontakt', 'xem':'besichtigen', 'xem nhà':'Besichtigung', 'là':'ist', 'ạ':'',
}).map(([k, v]) => [k.split(' '), v]).sort((a, b) => b[0].length - a[0].length);
const VI_MAX = Math.max(...VI_DICT.map(e => e[0].length));
const VI_IDX = new Map(); for(const e of VI_DICT){ const k = e[0][0]; if(!VI_IDX.has(k)) VI_IDX.set(k, []); VI_IDX.get(k).push(e); }
const viNum = s => s.replace('.', ',');
// einzelne Wörter mit Zahl: 2pn, 2wc, 2pn2wc, q7, 12tr, 1tr8, 12,5tr, 3p (vor „ngủ“)
function viWord(w, next){
  let m;
  if((m = w.match(/^(\d+)pn(\d+)(wc|vs)$/))) return [`${m[1]} Schlafzimmer ${m[2]} Bäder`, 1];
  if((m = w.match(/^(\d+)(pn|phòng|bedroom|br)$/))) return [`${m[1]} Schlafzimmer`, 1];
  if((m = w.match(/^(\d+)p$/)) && next === 'ngủ') return [`${m[1]} Schlafzimmer`, 2];
  if((m = w.match(/^(\d+)(wc|vs|toilet)$/))) return [`${m[1]} ${m[1] === '1' ? 'Bad' : 'Bäder'}`, 1];
  if((m = w.match(/^q\.?(\d{1,2})$/))) return [`Bezirk ${m[1]}`, 1];
  if((m = w.match(/^(\d+(?:[.,]\d+)?)(?:tr|triệu|trieu)(\d)?$/))) return [`${m[1].replace('.', ',')}${m[2] ? ',' + m[2] : ''} Mio ₫`, 1];
  if((m = w.match(/^(\d+)ty(\d)?$/))) return [`${m[1]}${m[2] ? ',' + m[2] : ''} Mrd ₫`, 1];
  if((m = w.match(/^(\d+)(tầng|lầu)$/))) return [`${m[1]} Etagen`, 1];
  return null;
}
// Übersetzt einen Titel. Rückgabe null, wenn er nicht vietnamesisch ist oder nichts erkannt wurde.
function viTitle(s){
  if(!s) return null;
  s = s.normalize('NFC');
  if(!VI_RX.test(s)) return null;
  if(/\b(for rent|for lease|bedroom|apartment for)\b/i.test(s)) return null;
  const parts = s.match(/\p{N}+(?:[.,]\p{N}+)*[\p{L}\p{N}]*|\p{L}[\p{L}\p{N}]*|[^\p{L}\p{N}]+/gu) || [];
  const words = [], seps = [];   // seps[i] = Trenner vor words[i]
  let pending = '';
  for(const p of parts){ if(/^[\p{L}\p{N}]/u.test(p)){ seps.push(pending); words.push(p); pending = ''; } else pending += p; }
  const tail = pending, low = words.map(w => w.toLowerCase());
  const out = []; let hit = 0, i = 0;
  while(i < words.length){
    let done = false;
    const nw = viWord(low[i], low[i+1]);
    if(nw){ out.push([seps[i], nw[0]]); hit += nw[1]; i += nw[1]; continue; }
    for(const [k, v] of VI_IDX.get(low[i]) || []){
      if(i + k.length > words.length) continue;
      let ok = true;
      for(let j = 0; j < k.length; j++){ if(low[i+j] !== k[j] || (j && !/^\s*$/.test(seps[i+j]))) { ok = false; break; } }
      if(!ok) continue;
      // Zahl vor „triệu“ / „phòng ngủ“ bleibt davor stehen, die Wörter werden ersetzt
      out.push([seps[i], v]); hit += k.length; i += k.length; done = true; break;
    }
    if(!done){ out.push([seps[i], words[i]]); i++; }
  }
  if(!hit) return null;
  const same = x => x.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
  let r = out.map(([sep, w]) => (w === '' ? '' : sep + w)).join('') + tail;
  r = r.replace(/\s+/g, ' ').replace(/\s+([,.:!?)])/g, '$1').replace(/^[\s,.:]+/, '').trim();
  r = r.replace(/^((?:dringend |schnell |langfristig )?zu vermieten)\s*:?\s*/i, '$1: ');
  r = r.replace(/\b(\d+(?:,\d+)?) Mio ₫ ?\/ ?(th|tháng|Monat)\b/gi, '$1 Mio ₫ im Monat').replace(/\/ ?th\b/gi, ' im Monat');
  r = r.replace(/\b(\d+)\.(\d+) (Mio|Mrd) ₫/g, '$1,$2 $3 ₫').replace(/\b([2-9]|\d\d) Etage\b/g, '$1 Etagen').replace(/\b([2-9]) Bad\b/g, '$1 Bäder');
  if(same(r) === same(s)) return null;
  return r.charAt(0).toUpperCase() + r.slice(1);
}
if(typeof module !== 'undefined') module.exports = { viTitle, VI_RX, VI_DICT };
