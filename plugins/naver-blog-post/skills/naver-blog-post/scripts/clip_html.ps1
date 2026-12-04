param([string]$Path)
# HTML 조각 파일을 Windows 클립보드에 'HTML Format'(CF_HTML)으로 넣는다.
# 브라우저의 navigator.clipboard는 HTML을 다시 가공해서 서식이 바뀌므로 이 방식을 쓴다.
Add-Type -AssemblyName System.Windows.Forms
$u = New-Object System.Text.UTF8Encoding($false)
$frag = [IO.File]::ReadAllText($Path, $u)
$pre = '<html><body><!--StartFragment-->'
$post = '<!--EndFragment--></body></html>'
$hdr = "Version:0.9`r`nStartHTML:{0:D10}`r`nEndHTML:{1:D10}`r`nStartFragment:{2:D10}`r`nEndFragment:{3:D10}`r`n"
$hl = $u.GetByteCount(($hdr -f 0, 0, 0, 0))
$sf = $hl + $u.GetByteCount($pre)
$ef = $sf + $u.GetByteCount($frag)
$eh = $ef + $u.GetByteCount($post)
$cf = ($hdr -f $hl, $eh, $sf, $ef) + $pre + $frag + $post
$d = New-Object System.Windows.Forms.DataObject
$d.SetData('HTML Format', (New-Object IO.MemoryStream(, $u.GetBytes($cf))))
$d.SetText(($frag -replace '<[^>]+>', ''))
[System.Windows.Forms.Clipboard]::SetDataObject($d, $true)
