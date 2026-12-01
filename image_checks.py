"""Technical image validation only; never sends images to a model."""
import io
import warnings
from PIL import Image


def validate_requirements(requirements):
    if not isinstance(requirements, dict) or set(requirements)-{'width','height','min_width','max_width','min_height','max_height','max_bytes','format','alpha'}:
        raise ValueError('无效的交付规格。')
    for k in ('width','height','min_width','max_width','min_height','max_height','max_bytes'):
        if k in requirements and (type(requirements[k]) is not int or requirements[k]<=0):
            raise ValueError('规格必须为正整数。')
    if requirements.get('format') not in (None,'PNG','JPEG','PNG/JPEG') or requirements.get('alpha') not in (None,'required','forbidden'):
        raise ValueError('无效的格式或透明通道要求。')
    for dimension in ('width','height'):
        lower=requirements.get('min_'+dimension,1)
        upper=requirements.get('max_'+dimension,10**12)
        if lower>upper or (dimension in requirements and not lower<=requirements[dimension]<=upper):
            raise ValueError('尺寸要求相互矛盾。')


def inspect_image(raw, name, requirements):
    validate_requirements(requirements)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as im:
                facts={'width':im.width,'height':im.height,'format':im.format,'alpha':'A' in im.getbands() or 'transparency' in im.info,'bytes':len(raw)}
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
        if facts['format'] not in ('PNG','JPEG'):
            return {'status':'unsupported','issues':['仅支持 PNG/JPEG。']}
        issues=[]
        if not name.lower().endswith(('.png',) if facts['format']=='PNG' else ('.jpg','.jpeg')):
            issues.append('文件扩展名与实际格式不一致。')
        for key in ('width','height','format'):
            if key=='format' and requirements.get(key)=='PNG/JPEG':
                continue
            if key in requirements and facts[key]!=requirements[key]:
                issues.append(f'{key} 不符：实际 {facts[key]}，要求 {requirements[key]}。')
        for dimension in ('width','height'):
            if facts[dimension]<requirements.get('min_'+dimension,1):
                issues.append(f'{dimension} 小于最小值。')
            if facts[dimension]>requirements.get('max_'+dimension,10**12):
                issues.append(f'{dimension} 超过最大值。')
        if requirements.get('max_bytes') and len(raw)>requirements['max_bytes']:
            issues.append('文件大小超过限制。')
        if requirements.get('alpha')=='required' and not facts['alpha']:
            issues.append('缺少要求的透明通道。')
        if requirements.get('alpha')=='forbidden' and facts['alpha']:
            issues.append('文件含有不允许的透明通道。')
        return {'status':'fail' if issues else 'pass','facts':facts,'issues':issues,
                'scope':'仅验证技术属性；透明通道不代表存在透明像素。不分析画面。'}
    except (OSError,SyntaxError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        return {'status':'invalid','issues':['文件无法完整解码，或超出安全像素限制。']}
