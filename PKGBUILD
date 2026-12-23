# Maintainer: RembrandtZ4
pkgname=neo-explorer
pkgver=1.3.64
pkgrel=1
pkgdesc="Windows 11 style file manager for KDE Plasma (Neo11 look)"
arch=('any')
url="https://github.com/RembrandtZ4/Neo-Explorer"
license=('GPL-3.0-or-later')
depends=('python' 'pyside6')
optdepends=('qt6-multimedia-ffmpeg: Videos und Musik im Vorschaufenster abspielen'
            'poppler: PDF-Seiten im Vorschaufenster'
            'kio-fuse: Netzwerkadressen (smb://, sftp:// …) öffnen'
            'kde-cli-tools: Papierkorb, Eigenschaften, Öffnen mit'
            'konsole: Im Terminal öffnen'
            'qt6-imageformats: Vorschaubilder für WebP, TIFF u. a.'
            'ffmpegthumbnailer: Vorschaubilder für Videos (alternativ ffmpeg)'
            'ffmpeg: Vorschaubilder für Videos, Spalten Länge/Interpret'
            'poppler: Vorschaubilder für PDFs'
            '7zip: Entpacken/Komprimieren (7z, RAR entpacken)'
            'exiftran: Bilder verlustfrei drehen'
            'libx11: Unschärfe hinter dem Fenster (über XWayland)'
            'neo11-icons: eigene flache Symbole „Neo11“ (github.com/RembrandtZ4/Neo11-Icons, install-neo11.sh)')
# makepkg findet lokale Quellen nur über den Dateinamen – deshalb flach halten
source=('neoexplorer.py' 'neoexplorer.desktop' 'neoexplorer.svg' 'LICENSE')
sha256sums=('SKIP' 'SKIP' 'SKIP' 'SKIP')

package() {
    install -Dm755 neoexplorer.py "$pkgdir/usr/lib/neo-explorer/neoexplorer.py"
    install -dm755 "$pkgdir/usr/bin"
    ln -s /usr/lib/neo-explorer/neoexplorer.py "$pkgdir/usr/bin/neoexplorer"
    install -Dm644 neoexplorer.desktop "$pkgdir/usr/share/applications/neoexplorer.desktop"
    install -Dm644 neoexplorer.svg "$pkgdir/usr/share/icons/hicolor/scalable/apps/neoexplorer.svg"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
