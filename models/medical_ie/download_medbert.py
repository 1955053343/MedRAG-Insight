# from huggingface_hub import snapshot_download
#
# snapshot_download(
#     repo_id="trueto/medbert-kd-chinese",
#     local_dir=r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\models\medical_ie\base\medbert-kd-chinese",
#     ignore_patterns=["*.msgpack"]
# )

from huggingface_hub import snapshot_download

snapshot_download(
    repo_id="iioSnail/bert-base-chinese-medical-ner",
    local_dir=r"F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server\models\medical_ie\ner\bert-medical-ner",
    local_dir_use_symlinks=False
)