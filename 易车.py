# -*- coding: utf-8 -*-
import csv
import time
from selenium import webdriver
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
import requests
from bs4 import BeautifulSoup
import re  


# =================================================================================
from io import BytesIO
from fontTools.ttLib import TTFont

FONT_URL = 'https://static1.bitautoimg.com/yc-pc/comment/font/yc-ft.woff'

def create_font_map():
    """
    下载字体文件，并直接从其内部结构中提取“乱码->真汉字”的映射。
    此方法不再依赖任何外部的、写死的字符串。
    """
    try:
        print("正在下载并解析字体文件以创建解码字典 (新方法)...")
        response = requests.get(FONT_URL)
        response.raise_for_status()
        font_file = BytesIO(response.content)
        font = TTFont(font_file)

        # 获取字体中字符编码 -> 字形名称的映射关系
        # 例如 {60517: 'uni597D'}
        unicode_map = font.getBestCmap()
        
        char_map = {}
        for char_code, glyph_name in unicode_map.items():
            # 字形名称的格式是 'uniXXXX', XXXX是真实汉字的Unicode十六进制
            if glyph_name.startswith('uni'):
                try:
                    # 1. 提取 'uni' 后面的十六进制部分: 'uni597D' -> '597D'
                    # 2. 将十六进制转为十进制整数: '597D' -> 22909
                    real_char_code = int(glyph_name[3:], 16)
                    # 3. 将十进制Unicode码转为真实汉字: 22909 -> '好'
                    real_char = chr(real_char_code)
                    # 4. 字典的键是乱码字符本身，值是真实汉字
                    char_map[chr(char_code)] = real_char
                except ValueError:
                    continue
        
        print("解码字典创建成功！")
        return char_map

    except Exception as e:
        print(f"创建解码字典时出错: {e}")
        return None

def decode_text(encoded_text, font_map):
    """使用新的映射字典，通过maketrans进行全文替换"""
    if not font_map or not encoded_text:
        return encoded_text
    
    translation_table = str.maketrans(font_map)
    # 直接应用翻译表，一次性替换所有乱码
    return encoded_text.translate(translation_table)

def get_all_review_links_by_url_pattern(driver, base_url):
    """【你的原始函数，完全未做任何修改】"""
    review_links = []
    page = 1
    while True:
        if page == 1: url = base_url
        else: url = f"{base_url.rstrip('/')}-{page}.html"
        print(f"Selenium正在访问列表页: {url}")
        driver.get(url)
        try:
            wait = WebDriverWait(driver, 20)
            link_elements = wait.until(EC.presence_of_all_elements_located((By.XPATH, "//div[contains(@class, 'cm-content-box')]//div[contains(@class, 'cm-content-moudle')]/a")))
            if not link_elements:
                print("当前页没有找到评论链接，判定为列表页已全部访问完毕。")
                break
            new_links_on_page = 0
            for link_tag in link_elements:
                href = link_tag.get_attribute('href')
                if href and href not in review_links:
                    review_links.append(href)
                    new_links_on_page += 1
            if new_links_on_page == 0 and page > 1:
                 print("连续页面未找到新链接，判定为收集完成。")
                 break
            print(f"第 {page} 页找到 {new_links_on_page} 个新链接。目前总计 {len(review_links)} 个链接。")
            page += 1
            time.sleep(1)
        except TimeoutException:
            print(f"在第 {page} 页等待评论列表超时，判定为列表页已全部访问完毕。")
            break
    return review_links

# =================================================================================
# [修改后的抓取函数 - 开始]
# =================================================================================
def scrape_single_review_statically(url, writer, decoder_map):
    """
    1. 增加 评论id 和 用户id 的抓取。
    2. 移除其他多余字段的抓取。
    3. 调整写入CSV文件的数据顺序。
    """
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
    try:
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')

        # 1. 从URL中提取评论ID
        review_id = url.split('/')[-1].split('.')[0] if url else 'N/A'
        
        # 2. 抓取用户昵称
        user_name = soup.select_one(".dj-user > p").text.strip()
        
        # 3. 抓取用户ID
        user_id = 'N/A' # 默认为N/A
        user_link_tag = soup.select_one(".dj-user > a")
        if user_link_tag and user_link_tag.has_attr('href'):
            user_page_url = user_link_tag['href']
            match = re.search(r'u(\d+)', user_page_url)
            if match:
                user_id = match.group(1)

        # 4. 抓取发布时间
        publish_date = soup.select_one(".publish-time").text.strip()
        
        # 5. 抓取并解码评论正文
        encrypted_content = soup.select_one(".tcid-des").text.strip()
        decoded_content = decode_text(encrypted_content, decoder_map)
        
        # 按照新的字段顺序写入文件: 评论id, 用户昵称, 用户id, 发布时间, 评论正文
        writer.writerow([review_id, user_name, user_id, publish_date, decoded_content])
        
        return True
    except Exception as e:
        print(f"   - 在页面 {url} 解析时发生错误: {e}，跳过。")
        return False

def main_scraper(car_id, car_name, start_url):
    """
    【已按您的要求修改】
    修改内容:
    1. 调整了写入CSV文件的表头
    """
    DECODE_MAP = create_font_map()
    if not DECODE_MAP:
        print("❌ 因解码字典创建失败，程序终止。")
        return
    try:
        print("正在自动检测并配置ChromeDriver...")
        service = Service(ChromeDriverManager().install())
        options = webdriver.ChromeOptions()
        # options.add_argument('--headless')
        options.add_argument('start-maximized')
        options.add_argument('--log-level=3')
        driver = webdriver.Chrome(service=service, options=options)
        print("ChromeDriver配置成功！")
    except Exception as e:
        print(f"❌ 自动配置驱动时出错。\n错误详情: {e}")
        return
        
    file_name = f'yiche_{car_name}_reviews.csv' # 修改文件名以防覆盖
    print(f"将要创建文件: {file_name}")
    
    try:
        with open(file_name, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            # 【修改点】根据您的要求修改CSV文件的表头
            writer.writerow(['评论id', '用户昵称', '用户id', '发布时间', '评论正文'])
    except IOError as e:
        if 'driver' in locals(): driver.quit()
        print(f"文件创建失败: {e}")
        return

    all_links = get_all_review_links_by_url_pattern(driver, start_url)
    driver.quit()
    print(f"\n--- 链接收集完成，总共找到 {len(all_links)} 条评论链接。---\n")
    if not all_links:
        print("未能收集到任何评论链接，程序结束。")
        return
        
    successful_scrapes = 0
    print("--- 开始用高速模式访问每个详情页并抓取完整数据 ---")
    with open(file_name, mode='a', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        for i, link in enumerate(all_links):
            print(f"正在处理第 {i+1} / {len(all_links)} 个链接...")
            if scrape_single_review_statically(link, writer, DECODE_MAP):
                successful_scrapes += 1
            time.sleep(0.2)
            
    print(f"\n🎉 爬取任务全部完成！")
    print(f"总共找到 {len(all_links)} 条评论，成功抓取了 {successful_scrapes} 条。")
    print(f"数据已保存到文件: {file_name}")


if __name__ == '__main__':
    car_id = "5845"
    car_name = "特斯拉model3"
    koubei_url = "https://dianping.yiche.com/model3/koubei/"
    main_scraper(car_id, car_name, koubei_url)