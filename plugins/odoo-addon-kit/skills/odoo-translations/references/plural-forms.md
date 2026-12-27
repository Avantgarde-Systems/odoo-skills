# Plural-Forms headers

Put the line into the `.po` header of each language (`"Plural-Forms: ...\n"`).

| Language | Code | Plural-Forms |
|---|---|---|
| Ukrainian | uk | `nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 \|\| n%100>=20) ? 1 : 2);` |
| Russian | ru | same as Ukrainian |
| Polish | pl | `nplurals=3; plural=(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 \|\| n%100>=20) ? 1 : 2);` |
| Czech, Slovak | cs, sk | `nplurals=3; plural=(n==1) ? 0 : (n>=2 && n<=4) ? 1 : 2;` |
| German, Dutch, Spanish, Italian, English, Swedish, Danish, Norwegian | de, nl, es, it, en, sv, da, nb | `nplurals=2; plural=(n != 1);` |
| French, Portuguese (Brazil), Turkish | fr, pt_BR, tr | `nplurals=2; plural=(n > 1);` |
| Portuguese (Portugal) | pt | `nplurals=2; plural=(n != 1);` |
| Romanian | ro | `nplurals=3; plural=(n==1 ? 0 : (n==0 \|\| (n%100 > 0 && n%100 < 20)) ? 1 : 2);` |
| Arabic | ar | `nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 ? 4 : 5);` |
| Chinese, Japanese, Korean, Vietnamese, Indonesian, Thai | zh_CN, ja, ko, vi, id, th | `nplurals=1; plural=0;` |

(In the file, `\|\|` is written `||`; the backslashes only escape the table.)

Odoo itself rarely uses `msgid_plural`; most modules write two separate strings ("1 line", "%s lines") or
avoid the plural. The header still has to be valid, or tools that compile `.po` files reject it.
