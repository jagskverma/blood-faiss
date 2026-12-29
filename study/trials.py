"""Stage trial kernels from the frozen Blood source. See study/trial.sh."""
from pathlib import Path
p=Path('baseline/flat.blood.txt').read_text()
a=p.index('                let cut=ds[base]')
b=p.index('            s+=n',a)
p=p[:a]+'''                let bias=if ip { 0.0f32 } else { qn[r+i] }
                select_row(block[i*n..i*n+n],bn,bias,ip,s,mut ds[base..base+k],mut ids[base..base+k])
            }
'''+p[b:]
p=p.replace('priv fn tiles(',Path('study/mask.txt').read_text()+'\npriv fn tiles(')
Path('build/mask.blood.txt').write_text(p)
p=p.replace('if ip { -1.0f32 } else { -2.0f32 }','1.0f32').replace('if !ip { scores=scores+(q+std.simd.f32x8.load_slice(bn,s+j)) }','if ip { scores=std.simd.f32x8.neg(scores) } else { scores=(q+std.simd.f32x8.load_slice(bn,s+j))-(scores+scores) }').replace('if !ip { x+=bias+bn[s+j];', 'if ip { x= -x } else { x=(bias+bn[s+j])-(x+x);')
Path('build/unit.blood.txt').write_text(p)
for width in (512,2048,4096):
    Path(f'build/db{width}.blood.txt').write_text(p.replace('1024',str(width)))
# Vary query size independently of the score width.
for width,height in ((4096,64),(4096,128),(4096,512),(8192,128),(16384,64)):
    Path(f'build/t{width}x{height}.blood.txt').write_text(p.replace('1024',str(width)).replace('256',str(height)))
p=p.replace('priv fn select_row(',Path('study/packed.txt').read_text()+'\npriv fn select_row(')
p=p.replace('ip:bool,s:u64,mut ds:', 'ip:bool,s:u64,packed:bool,mut ds:')
p=p.replace('    let q=std.simd.f32x8.splat(bias)', '''    if packed && s==0 {
        while j<k {
            let y=row[j]
            let x=(bias+bn[j])-(y+y)
            keys_placeholder
            j+=1
        }
        let h=k/2
        while h>0 {
            h-=1
            let key=ids[h]
            replace_max(mut ids,k,h,key)
        }
        cut=unscore(ids[0])
    }
    let q=std.simd.f32x8.splat(bias)'''.replace('keys_placeholder','ids[j]=pair(if x>0.0 { x } else { 0.0f32 },j)'))
for j,indent in [('s+j+lane',20),('s+j',12)]:
    spaces=' '*indent
    old=f'sink(mut ds,mut ids,k,x,({j}).to_i64())\n{spaces}cut=ds[0]'
    new=f'''if packed {{
{spaces}    replace_max(mut ids,k,0,pair(x,{j}))
{spaces}    cut=unscore(ids[0])
{spaces}}} else {{
{spaces}    sink(mut ds,mut ids,k,x,({j}).to_i64())
{spaces}    cut=ds[0]
{spaces}}}'''
    assert old in p
    p=p.replace(old,new)
p=p.replace('if !ip && x<0.0','if !ip && x<=0.0').replace('if x<0.0 { x=0.0 }','if x<=0.0 { x=0.0 }')
p=p.replace('    while j<row.len() {','    if packed { cut=unscore(ids[0]) }\n    while j<row.len() {')
p=p.replace('    let bn=norms','    let packed=packable(ip,nb,k)\n    let bn=norms')
p=p.replace('bn,bias,ip,s,mut ds','bn,bias,ip,s,packed,mut ds').replace('    let cut=ds[0]\n    let k=', '    let cut=if packed && s>0 { unscore(ids[0]) } else { ds[0] }\n    let k=')
p=p.replace('        finish(mut ds[start..start+k],mut ids[start..start+k],ip)','''        if path is .Blas && packable(ip,size(index),k) {
            unpack(mut ds[start..start+k],mut ids[start..start+k])
        } else {
            finish(mut ds[start..start+k],mut ids[start..start+k],ip)
        }''')
p+='\npriv fn packable(ip:bool,nb:u64,k:u64) -> bool { !ip && nb<=4294967296 && k<=nb && k<=1024 && k>1 }\n'
Path('build/packed.blood.txt').write_text(p)
for width,height in ((2048,128),(4096,128),(4096,256)):
    Path(f'build/p{width}x{height}.blood.txt').write_text(p.replace('limit(nb,1024)',f'limit(nb,{width})').replace('limit(nb-s,1024)',f'limit(nb-s,{width})').replace('256',str(height)))
