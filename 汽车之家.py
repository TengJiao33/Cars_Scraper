import requests
import pandas as pd
import time
import os
from bs4 import BeautifulSoup

def scrape_autohome_koubei(series_id, car_name, pages_to_scrape=999):
    """

    :param series_id: 目标车型的车系ID (例如 凯美瑞是110, 雅阁是78)。
    :param car_name: 目标车型的名称 (例如 "凯美瑞", "雅阁")，用于文件名。
    :param pages_to_scrape: 计划爬取的最大页数，程序会自动在末页停止。
    """
    base_url = "https://koubeiipv6.app.autohome.com.cn/pc/series/list"
    detail_url_template = "https://k.autohome.com.cn/detail/view_{}.html"

    headers = {
        "accept": "application/json, text/plain, */*",
        "referer": "https://k.autohome.com.cn/",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    }

    all_reviews_data = []
    print(f"任务开始：准备爬取车型 '{car_name}' (Series ID: {series_id}) 的全部口碑数据...")
    print(f"计划爬取最多 {pages_to_scrape} 页。")
    print("-" * 50)

    for page_index in range(1, pages_to_scrape + 1):
        # 动态使用传入的 series_id
        params = {
            "pm": 3, "seriesId": series_id, "pageIndex": page_index, "pageSize": 20,
            "yearid": 0, "ge": 0, "seriesSummaryKey": 0, "order": 0
        }

        try:
            response_list = requests.get(base_url, headers=headers, params=params, timeout=20)
            response_list.raise_for_status()
            data = response_list.json()
            reviews_list = data.get('result', {}).get('list', [])

            if not reviews_list:
                print(f"\n在第 {page_index} 页没有找到 '{car_name}' 的数据，已到达最后一页。爬取任务正常结束。")
                break

            print(f"正在处理 '{car_name}' 第 {page_index} 页列表，包含 {len(reviews_list)} 条口碑...")

            for review in reviews_list:
                detail_id = review.get('showId')
                if not detail_id: continue

                detail_url = detail_url_template.format(detail_id)
                
                try:
                    time.sleep(1)
                    response_detail = requests.get(detail_url, headers=headers, timeout=20)
                    response_detail.raise_for_status()
                    
                    soup = BeautifulSoup(response_detail.text, 'lxml')

                    # --- 字段提取 ---
                    # 提取用户名和用户ID
                    user_name_tag = soup.find('a', id='user_nickname')
                    user_name = '未找到'
                    user_id = '未找到'
                    if user_name_tag:
                        user_name = user_name_tag.get_text(strip=True)
                        user_profile_link = user_name_tag.get('href')
                        if user_profile_link:
                            try:
                                # 假设用户ID在链接的路径中，例如 //i.autohome.com.cn/1234567/
                                user_id = user_profile_link.strip('/').split('/')[-1]
                            except Exception:
                                user_id = '提取失败'

                    # 提取发布日期
                    purchase_info = {}
                    info_list = soup.select('ul.car-info li.item-info')
                    for item in info_list:
                        name_div = item.find('div', class_='name')
                        key_div = item.find('div', class_='key')
                        if name_div and key_div:
                            key = name_div.get_text(strip=True).replace('：', '')
                            value = key_div.get_text(strip=True)
                            purchase_info[key] = value
                    
                    publish_date = purchase_info.get('购买时间', '未找到')

                    # 提取评论正文
                    review_texts = []
                    all_kb_items = soup.find_all('div', class_='kb-item')
                    for item in all_kb_items:
                        content_tag = item.find('p', class_='kb-item-msg')
                        if content_tag:
                            text = content_tag.get_text(strip=True)
                            if text: review_texts.append(text)
                    
                    full_review_body = ' '.join(review_texts)

                    # --- 数据整理 ---
                    review_data = {
                        "评论ID": detail_id,
                        "用户昵称": user_name,
                        "用户ID": user_id,
                        "发布日期": publish_date,
                        "点赞数": review.get('helpfulcount', 0),
                        "评论数": review.get('commentcount', 0),
                        "评论正文": full_review_body if full_review_body else '未找到正文',
                    }
                    all_reviews_data.append(review_data)

                except requests.exceptions.RequestException as e:
                    print(f"  - [警告] 请求口碑详情页 {detail_id} 失败: {e}，已跳过。")
                except Exception as e:
                    print(f"  - [警告] 解析口碑 {detail_id} 时出错: {e}，已跳过。")
        
        except Exception as e:
            print(f"[错误] 请求列表页 {page_index} 失败: {e}，任务中断。")
            break

    if not all_reviews_data:
        print(f"\n未能爬取到关于 '{car_name}' 的任何数据。")
        return

    # 定义CSV文件的列顺序
    columns_order = ["评论ID", "用户昵称", "用户ID", "发布日期", "点赞数", "评论数", "评论正文"]
    
    # 动态生成文件名
    output_filename = f'autohome_{car_name}_reviews.csv'
    df = pd.DataFrame(all_reviews_data)
    
    # 按照指定顺序重新排列
    df = df[columns_order]
    
    df.to_csv(output_filename, index=False, encoding='utf-8-sig')

    print("-" * 50)
    print("任务圆满完成！")
    print(f"数据已成功保存到文件: {os.path.abspath(output_filename)}")
    print(f"总共为 '{car_name}' 爬取了 {len(all_reviews_data)} 条完整口碑数据。")


if __name__ == "__main__":
    
    # 1. 设置目标车型的 Series ID
    # 例如：比亚迪海豹 (6394), 凯美瑞 (110), 雅阁 (78)
    TARGET_SERIES_ID = 110
    
    # 2. 设置目标车型的名称 (用于文件名)
    TARGET_CAR_NAME = "丰田凯美瑞" 
    
    # 执行爬取任务
    scrape_autohome_koubei(TARGET_SERIES_ID, TARGET_CAR_NAME)